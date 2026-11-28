| model                          |       size |     params | backend    | threads |            test |                  t/s |
| ------------------------------ | ---------: | ---------: | ---------- | ------: | --------------: | -------------------: |
| qwen2 1B Q4_K - Medium         | 462.96 MiB |   630.17 M | CPU        |       4 |           pp128 |         32.97 ± 0.00 |
| qwen2 1B Q4_K - Medium         | 462.96 MiB |   630.17 M | CPU        |       4 |            tg64 |         16.68 ± 0.03 |
| qwen2 1B Q4_K - Medium         | 462.96 MiB |   630.17 M | CPU        |       6 |           pp128 |         48.12 ± 0.00 |
| qwen2 1B Q4_K - Medium         | 462.96 MiB |   630.17 M | CPU        |       6 |            tg64 |         22.76 ± 0.03 |
| qwen2 1B Q4_K - Medium         | 462.96 MiB |   630.17 M | CPU        |       8 |           pp128 |         63.15 ± 0.41 |
| qwen2 1B Q4_K - Medium         | 462.96 MiB |   630.17 M | CPU        |       8 |            tg64 |         27.37 ± 0.16 |

build: 9c003a9 (1)
