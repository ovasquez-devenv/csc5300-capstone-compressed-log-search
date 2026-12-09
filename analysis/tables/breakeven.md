| Label | Text bytes | Baseline | FM-index build median s | Saving per query ms | Break even queries |
| --- | --- | --- | --- | --- | --- |
| 1mb | 1,000,024 | str.find | 1.185 | 0.2016 | 5,878 |
| 1mb | 1,000,024 | naive scan | 1.185 | 5.7232 | 208 |
| 2mb | 2,000,082 | str.find | 2.080 | 0.8132 | 2,558 |
| 2mb | 2,000,082 | naive scan | 2.080 | 4.5756 | 455 |
| 5mb | 5,000,068 | str.find | 6.793 | 2.1090 | 3,222 |
| 5mb | 5,000,068 | naive scan | 6.793 | 29.8481 | 228 |
| 10mb | 10,000,051 | str.find | 17.029 | 3.1335 | 5,435 |
| 20mb | 20,000,003 | str.find | 37.270 | 8.5832 | 4,343 |
