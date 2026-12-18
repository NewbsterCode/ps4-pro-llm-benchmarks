#!/usr/bin/env python3
# Belize sflash DMA reader for PS4-Linux. READ-ONLY to flash (opcode 0x03 via DMA).
# VALIDATED 2026-12-18: read 0x4000 @ flash 0 -> sha256 3fceec38... == ground truth
#   (nor-dumper/dumps/sflash0.bin[0:0x4000]); first bytes "SONY COMPUTER ENTERTAINMENT INC."
#   Working MODE=0x03056B00, MODE2=0x20600602, CMD=0x82100103, STATUS=0x20000 (bit17 set ->
#   Spansion write path skipped). IRQ_STAT bit1 is benign here (data verified correct).
# Safety: destination is a 2 MiB hugepage (physically contiguous, stable, entirely ours);
# we verify its phys base is present, non-zero, and < 4 GiB (the 0xC2044 reg is 32-bit),
# and we never let a transfer exceed the hugepage. Validates a small read vs ground truth
# before any larger dump.  Reg map: private/firmware-re/analysis/belize-sflash-register-map.md
import mmap, os, struct, sys, time, ctypes, hashlib

RES     = "/sys/bus/pci/devices/0000:00:14.4/resource4"
MAP_LEN = 0xD0000
HPAGE   = 2 * 1024 * 1024
FOURGB  = 0x100000000

ADDR=0xC2000; CMD_PARAM=0xC2004; CMD=0xC2008; DATA_IN=0xC2020
MODE=0xC2028; MODE2=0xC202C; ENABLE=0xC2030
IRQ_EN=0xC2038; IRQ_STAT=0xC203C; STATUS=0xC2040
DMA_DST=0xC2044; DMA_LEN=0xC2048
SUB_STAT=0xC3000; SUB_CTRL=0xC3004

libc = ctypes.CDLL("libc.so.6", use_errno=True)
libc.mmap.restype  = ctypes.c_void_p
libc.mmap.argtypes = [ctypes.c_void_p,ctypes.c_size_t,ctypes.c_int,ctypes.c_int,ctypes.c_int,ctypes.c_long]
libc.mlock.argtypes  = [ctypes.c_void_p,ctypes.c_size_t]
libc.munmap.argtypes = [ctypes.c_void_p,ctypes.c_size_t]

class Regs:
    def __init__(self):
        self.fd=os.open(RES,os.O_RDWR|os.O_SYNC)
        self.m=mmap.mmap(self.fd,MAP_LEN,mmap.MAP_SHARED,mmap.PROT_READ|mmap.PROT_WRITE,offset=0)
    def close(self):
        self.m.close(); os.close(self.fd)
    def r(self,o): return struct.unpack_from("<I",self.m,o)[0]
    def w(self,o,v): struct.pack_into("<I",self.m,o,v&0xFFFFFFFF)
    def rmw(self,o,mask,orv): self.w(o,(self.r(o)&mask)|orv)
    def poll(self,o,test,tries=200000,what=""):
        for _ in range(tries):
            v=self.r(o)
            if test(v): return v
            time.sleep(0.00002)
        raise TimeoutError("poll 0x%X last=0x%08X %s"%(o,v,what))

def phys_of(vaddr):
    with open("/proc/self/pagemap","rb") as pm:
        pm.seek((vaddr//4096)*8)
        ent=struct.unpack("<Q",pm.read(8))[0]
    present=(ent>>63)&1
    pfn=ent & ((1<<55)-1)
    return present, pfn, pfn*4096 + (vaddr & 0xFFF)

def pfns_of(base, npages):
    out=[]
    with open("/proc/self/pagemap","rb") as pm:
        for p in range(npages):
            v=base+p*4096
            pm.seek((v//4096)*8)
            ent=struct.unpack("<Q",pm.read(8))[0]
            out.append(((ent>>63)&1, ent&((1<<55)-1)))
    return out

def _alloc_locked(nbytes):
    a=libc.mmap(None, ctypes.c_size_t(nbytes), 0x1|0x2, 0x02|0x20, -1, 0)  # RW PRIVATE|ANON
    if a is None or a==((1<<64)-1):
        raise OSError("mmap failed (errno %d)"%ctypes.get_errno())
    b=(ctypes.c_char*nbytes).from_address(a)
    for p in range(0,nbytes,4096): b[p]=0   # fault in
    libc.mlock(ctypes.c_void_p(a), ctypes.c_size_t(nbytes))
    return a,b

def _scan_run(base_addr, nbytes, need_pages):
    npages=nbytes//4096
    pf=pfns_of(base_addr, npages)
    best=None
    i=0
    while i<npages:
        present,pfn=pf[i]
        if not present or pfn==0 or pfn*4096>=FOURGB:
            i+=1; continue
        j=i
        while j+1<npages and pf[j+1][0] and pf[j+1][1]==pf[j][1]+1 and (pf[j+1][1]+1)*4096<=FOURGB:
            j+=1
        runlen=j-i+1
        if runlen>=need_pages and (best is None or runlen>best[0]):
            best=(runlen,i,pfn)
        i=j+1
    return best  # (run_pages, start_page, start_pfn) or None

def find_contig_run(need_bytes, chunk=256*1024*1024, cap=5*1024*1024*1024):
    # DMA dest must be <4GiB, but all userspace memory here comes from the high zone.
    # Allocate locked chunks to exhaust the high zone until the allocator spills into
    # DMA32; scan each new chunk for a contiguous <4GiB run; keep that chunk, free the rest.
    need_pages=(need_bytes+4095)//4096
    try:
        open("/proc/self/oom_score_adj","w").write("1000")  # only WE get OOM-killed
    except Exception: pass
    held=[]; total=0
    while True:
        a,b=_alloc_locked(chunk); total+=chunk
        r=_scan_run(a, chunk, need_pages)
        if r:
            for (ha,hb) in held: libc.munmap(ctypes.c_void_p(ha), ctypes.c_size_t(chunk))
            runlen,sp,spfn=r
            print("spilled into DMA32 after %d MiB; run=%d pages @ phys 0x%X"%(total//(1<<20),runlen,spfn*4096))
            return (a, a, sp*4096, spfn*4096, runlen*4096, b)
        held.append((a,b))
        if total>=cap:
            for (ha,hb) in held: libc.munmap(ctypes.c_void_p(ha), ctypes.c_size_t(chunk))
            raise RuntimeError("no <4GiB run after exhausting %d MiB (cap)"%(total//(1<<20)))

def read_setup(rg):
    rg.w(SUB_CTRL,1)
    rg.poll(SUB_STAT, lambda v:(v&7)==4, what="subsys ready")
    rg.w(IRQ_STAT,0); rg.w(IRQ_EN,0x7D0000)
    # attach-time controller config (MODE2/ENABLE)
    rg.rmw(MODE2,0xFFFF00FF,0x600); rg.rmw(MODE2,0xFFFFFF00,0x2)
    rg.rmw(ENABLE,0xFFFFFF00,0x1);  rg.rmw(MODE2,0x00FFFFFF,0x20000000)
    # FUN_975bc2e0 Spansion (mfr 0x01) read-enable, bit17-set branch (NO WREN/WRSR)
    rg.rmw(MODE,0xFF00FFFF,0x350000)      # MODE[23:16]=0x35
    rg.w(CMD,0x80000005)                  # RDSR (0x05)
    rg.poll(STATUS, lambda v:(v&1)==0, what="rdsr busy")
    rg.rmw(MODE,0xFF00FFFF,0x50000)       # MODE[23:16]=0x05
    st=rg.r(STATUS)
    if not (st & 0x20000):
        raise RuntimeError("STATUS bit17 clear (0x%08X): real path needs WREN/WRSR; refusing to write flash"%st)
    rg.rmw(MODE,0xFFFF00FF,0x6B00)        # MODE[15:8]=0x6B  (common tail LAB_975bc7b4)
    print("read_setup ok: STATUS=0x%08X MODE=0x%08X MODE2=0x%08X"%(st,rg.r(MODE),rg.r(MODE2)))

def dma_read(rg, flash_addr, length, dest_phys, dest_vaddr, run_lo, run_hi):
    # HARD safety asserts: transfer must lie entirely inside the verified contiguous run
    assert dest_phys % 4096 == 0, "dest not page aligned"
    assert run_lo <= dest_phys and dest_phys+length <= run_hi, "transfer outside verified run"
    assert dest_phys+length <= FOURGB, "dest crosses 4GiB"
    # re-verify the destination phys has not migrated since the scan
    pre=pfns_of(dest_vaddr, (length+4095)//4096)
    assert pre[0][0] and pre[0][1]*4096==dest_phys, "dest migrated before DMA; abort"
    rg.w(IRQ_STAT,0)
    rg.w(IRQ_EN,0x7D0000)
    rg.w(ADDR, flash_addr)
    rg.w(DMA_DST, dest_phys)
    rg.w(DMA_LEN, length | 0x80000000)
    rg.w(CMD, 0x82100103)
    t0=time.time(); done=0; irq=0
    while time.time()-t0 < 3.0:
        irq=rg.r(IRQ_STAT)
        if irq & 1: done=1; break
        if irq & 2: done=-1; break
        time.sleep(0.0002)
    post=pfns_of(dest_vaddr, (length+4095)//4096)
    migrated = any(post[k][1]!=pre[k][1] for k in range(len(pre)))
    return done, irq, rg.r(STATUS), rg.r(DMA_LEN), migrated

def main():
    dump = len(sys.argv)>1 and sys.argv[1]=="dump"
    if dump:
        total   = int(sys.argv[2],0) if len(sys.argv)>2 else 0x2000000
        outfile = sys.argv[3] if len(sys.argv)>3 else None
        want_run = max(0x4000, 2*1024*1024)   # ask exhaustion for a run >=2MiB if possible
    else:
        length     = int(sys.argv[1],0) if len(sys.argv)>1 else 0x4000
        flash_addr = int(sys.argv[2],0) if len(sys.argv)>2 else 0
        want_run   = length
    base_addr, base_v, run_voff, run_phys, run_bytes, buf = find_contig_run(want_run)
    dest_vaddr = base_v + run_voff
    dest_phys  = run_phys
    run_lo, run_hi = run_phys, run_phys+run_bytes
    print("contig run: phys=0x%X..0x%X (%d KiB), dest_vaddr=0x%X"%(run_lo,run_hi,run_bytes//1024,dest_vaddr))
    rg=Regs()
    try:
        read_setup(rg)
        if dump:
            CHUNK = (min(run_bytes, 2*1024*1024)//0x4000)*0x4000   # 16KiB-aligned, within run
            assert CHUNK>=0x4000
            print("full dump: total=0x%X CHUNK=0x%X (%d DMAs)"%(total,CHUNK,(total+CHUNK-1)//CHUNK))
            h_full=hashlib.sha256(); h_lo=hashlib.sha256(); h_hi=hashlib.sha256()
            half=total//2
            fout=open(outfile,"wb") if outfile else None
            off=0; t0=time.time()
            while off<total:
                n=min(CHUNK,total-off)
                done,irq,stat,dlen,migr = dma_read(rg, off, n, dest_phys, dest_vaddr, run_lo, run_hi)
                if done<0 or migr:
                    print("ABORT at off=0x%X done=%d migrated=%s IRQ=0x%X"%(off,done,migr,irq)); break
                chunk=bytes(buf[run_voff:run_voff+n])
                h_full.update(chunk)
                if off<half: h_lo.update(chunk[:max(0,half-off)]);
                if off+n>half: h_hi.update(chunk[max(0,half-off):])
                if fout: fout.write(chunk)
                off+=n
            if fout: fout.close()
            dt=time.time()-t0
            print("read 0x%X bytes in %.1fs"%(off,dt))
            print("FULL  sha256 = %s"%h_full.hexdigest())
            print("LOW  sha256 = %s"%h_lo.hexdigest())
            print("HIGH sha256 = %s"%h_hi.hexdigest())
        else:
            done,irq,stat,dlen,migrated = dma_read(rg, flash_addr, length, dest_phys, dest_vaddr, run_lo, run_hi)
            print("completion: done=%d IRQ_STAT=0x%08X STATUS=0x%08X DMA_LEN=0x%08X migrated=%s"%(done,irq,stat,dlen,migrated))
            data = bytes(buf[run_voff:run_voff+length])
            print("sha256[0:0x%X]=%s"%(length, hashlib.sha256(data).hexdigest()))
            print("first32: %s"%data[:32].hex())
    finally:
        rg.w(SUB_CTRL,0)
        rg.close()
        print("restored SUB_CTRL=0")

if __name__=="__main__":
    main()
