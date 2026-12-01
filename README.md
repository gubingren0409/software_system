# 上机作业 A4：GCC 与 Clang/LLVM 的优化比较

学号：10245102457<br>
姓名：谷秉仁

本实验比较 GCC 与 Clang 在四个优化等级下运行同一 C++ 求和测试的时间与程序大小。比较依据为三轮共 24 次独立构建和运行，参数、源码及计时方法保持一致。本文的时间均指整个 sum_sequence 程序，不能当作某一种求和算法的独立性能。

## Write-up 1：编译器环境与实际路径

正式执行环境为 WSL2 Ubuntu 24.04 LTS、x86_64、Linux 原生 ext4；CPU 为 AMD Ryzen 9 7940HX，Ubuntu 可见 32 个逻辑 CPU、约 7.4 GiB 内存。正式工程位于 `/home/gubingren/a4-stage3-20261123-local/A4`，没有在 Windows 挂载盘中执行性能测试。GCC/G++ 为 13.3.0，Clang/Clang++ 为 18.1.3。完整正式预检和运行前后负载、可用内存见 [环境记录](evidence/stage4/preflight-linux.json) 与每个原始记录目录中的 system-before.json / system-after.json。

下图是分析阶段对同一 Ubuntu 进行只读复核时，真实 xterm 窗口的截图，显示实际执行输出；不是正式测量时的现场截图。[命令及原始日志](evidence/analysis/compiler-gcc-commands.log) 和 [Clang 日志](evidence/analysis/compiler-clang-commands.log) 可逐项核对。

![GCC/G++ 路径与 ELF 检查](images/compiler-gcc-paths.png)

![Clang/Clang++ 路径与 ELF 检查](images/compiler-clang-paths.png)

| 命令入口（which） | 实际符号链接链 | readlink -f 最终文件 |
|---|---|---|
| /usr/bin/gcc | gcc → gcc-13 → x86_64-linux-gnu-gcc-13 | /usr/bin/x86_64-linux-gnu-gcc-13 |
| /usr/bin/g++ | g++ → g++-13 → x86_64-linux-gnu-g++-13 | /usr/bin/x86_64-linux-gnu-g++-13 |
| /usr/bin/clang | clang → ../lib/llvm-18/bin/clang | /usr/lib/llvm-18/bin/clang |
| /usr/bin/clang++ | clang++ → ../lib/llvm-18/bin/clang++ → clang | /usr/lib/llvm-18/bin/clang |

`which` 查询 PATH 中实际命中的入口；`ls -l` 查看当前一层链接；`namei -l` 展示路径分量及链接链；`readlink -f` 递归解析最终路径；`file -L` 跟随链接检查目标文件。实际输出将这四个入口都识别为 x86-64 的 ELF 64-bit LSB 动态链接可执行文件。只执行 file 而不跟随链接，可能仅得到“symbolic link”，不能据此说明编译器实体的架构。

符号链接将稳定命令名与具体版本、体系结构或安装目录分开，便于软件包管理和共存。这里 GCC 的 C/C++ 入口最终对应两个独立驱动文件；Clang 与 Clang++ 最终对应同一个驱动实体，通过调用名称选择语言和链接行为。不能因为最终路径相同就用 clang 替换 clang++ 编译链接 C++。本机链中没有 `/etc/alternatives`，不能将通用的 alternatives 机制误写为本机实测结果。两组驱动还会组织前端、汇编和链接等步骤，最终实体是驱动程序，并不表示全部编译工作都在这一个文件中完成。

## Write-up 2：测试案例与选择依据

测试集来自课程指定的原仓库 `https://gitlab.com/chriscox/CppPerformanceBenchmarks`，固定提交为 `f146846aebbd087ec58b23a3cdb3c5fbd26b5e34`。测试源文件为 [sum_sequence.cpp](code/sum_sequence.cpp)，采用 C++14，保留上游计算逻辑和公共头文件。

sum_sequence 比较不同序列求和写法。实际启用 17 种实现：std::accumulate，以及 accumulate1–accumulate16。C++17 条件下的 std::reduce 没有启用。它依次测试 int8_t、uint8_t、int16_t、uint16_t、int32_t、uint32_t、int64_t、uint64_t、float、double 十类输入；TestOneFunc 还会为适用输入生成不同累加类型，因此输出有 391 条子测试记录，不能直接按 17×10 计数。

| 实现 | 源码结构及优化机会 |
|---|---|
| std::accumulate | 标准库模板；考察抽象能否内联为直接循环 |
| accumulate1、2 | 下标循环与指针循环；单累加器形成循环携带依赖 |
| accumulate3、5、7、9、11 | 分别手工展开 2、4、8、16、32 次，仍使用单累加器 |
| accumulate4、6、8、10、12 | 对应展开宽度并使用多个独立累加器，最后合并 |
| accumulate13–16 | 以数组形式组织多个累加器，模拟向量结构，宽度为 4、8、16、32 |

正式命令为 `./sum_sequence 10000 3`。SIZE 恒为 8000；初始化值为 3。源码默认 iterations=6000000 没有改写，而由命令行覆盖为 10000。前六类执行 10000 次，main 中的 `iterations /= 4` 使 int64_t、uint64_t、float、double 执行 2500 次。这是原始测试规则，所有配置一致保留。

输入数组按顺序访问，每类工作集约 8–64 KB，具有较好空间局部性，适合观察缓存内重复计算、循环控制、累加依赖、整数提升和 SIMD 的差别。多累加器可以增加指令级并行，但展开过多可能增加寄存器压力和代码体积；这是源码层面的可能性，是否发生必须再看机器码。浮点加法存在舍入和顺序约束，未启用 fast-math，不能要求编译器任意重排为整数式向量归约。初始化值、长度和尾循环也影响优化条件。

选择该案例是因为目标清晰、不依赖外部服务、运行时间可控制、包含多种有解释价值的循环形式，而且原有 check_sum 可检查计算结果。检查以相应累加类型的语义计算期望值，不能把窄整数求和都视作无限精度的 24000。其局限是均匀常量输入、较小工作集、模板实例混合和顺序访问，不能代表大型随机访存、复杂分支或所有 C++ 应用。

## Write-up 3：Makefile 与源码处理

原仓库 Makefile 包含全部测试目标，`CFLAGS = $(INCLUDE) -O3`、`CPPFLAGS = -std=c++14 $(INCLUDE) -O3` 将优化级别写死。只更换编译器而没有实际改变最终命令，会把多个标称配置都编译成 O3；同时传入多个 -O 参数也会使生效参数难以审查。本工程采用单一 OPTLEVEL 并记录实际命令，[完整差异](evidence/analysis/makefile.diff) 可复核。

```make
# 上游关键设置
CFLAGS = $(INCLUDE) -O3
CPPFLAGS = -std=c++14 $(INCLUDE) -O3

# 本工程关键设置（完整文件见 Makefile）
OPTLEVEL ?= -O2
ITERATIONS ?= 10000
INIT_VALUE ?= 3
BINARIES = sum_sequence
override CFLAGS = -Icode $(OPTLEVEL)
override CPPFLAGS = -std=c++14 -Icode $(OPTLEVEL)
sum_sequence: code/sum_sequence.cpp $(wildcard code/*.h code/*.hpp)
    $(CXX) $(CPPFLAGS) $< -o $@
```

上方缩进仅为展示，实际 Makefile recipe 使用 Tab。BINARIES 限定构建对象；CC/CXX 选择配套 gcc/g++ 或 clang/clang++，覆盖 GNU make 内置默认值并拒绝不匹配组合；当前案例是 C++，实际编译调用 CXX。OPTLEVEL 只接受 -O0 至 -O3。ITERATIONS 与 INIT_VALUE 是运行参数，不是替换源码的宏；SIZE 仍由原始 const 定义。

`make report` 在构建后调用 scripts/report.py，记录命令、版本、输出和高精度 wall time；`make clean` 删除目标程序与对象文件，使每一组重新构建。头文件是显式依赖；输出通过 REPORT_FILE/METRICS_FILE 写入对应记录目录。CXXFLAGS/LDFLAGS 被固定为空，避免外部设置混入未记录的优化开关。本次分析没有修改这些设置。

源文件只是从原仓库组织到 code/，计算逻辑未改。其 SHA256 为 `ce7a373aa5fc9cd2fae3289b149ab7402051d8427619066dcba0640d38276254`；Makefile 为 `f4719a83a4e69f563da11c9c2daaa28e2364ee553203f5e403219d43978c75fc`。保留计算与正确性检查，避免因改算法、删子测试或替换输入而失去可比性。

## Write-up 4：自动化实验与真实性保障

实际流程是：设置编译器 → 设置优化等级 → make clean → 重新编译 → 运行测试 → 保存原始报告 → 记录时间及二进制大小 → 校验输出 → 保存结构化数据。GCC 和 Clang 各四个等级，每轮八配置，共三轮，合计 24 次独立构建和运行。固定种子 20261123，执行顺序如下：

| 轮次 | 实际执行顺序 |
|---|---|
| 1 | gcc-O3 → clang-O1 → gcc-O2 → gcc-O0 → clang-O0 → clang-O2 → gcc-O1 → clang-O3 |
| 2 | gcc-O2 → clang-O3 → gcc-O3 → clang-O0 → gcc-O0 → gcc-O1 → clang-O1 → clang-O2 |
| 3 | clang-O3 → gcc-O3 → gcc-O1 → gcc-O2 → clang-O2 → gcc-O0 → clang-O1 → clang-O0 |


随机化用于降低执行先后和宿主负载变化对单一配置的系统性偏向，不能消除这些干扰。实际收集器 [execute_formal.py](evidence/stage4/execute_formal.py) 使用已固定的 Makefile、report.py 与 validate.py，补充逐轮门禁、运行前后系统快照和命令级 CPU 计时；[原始计划](results/raw/formal-20261123T105321/plan.json) 与原始记录中的序号可核对。

每组先 clean 再编译，保存独立 binary、SHA256、build.log、clean.log、run.log、report.txt、metrics.json、metadata.json、编译器路径、stat 与 size 输出。每轮检查八配置完整性、编译与运行退出码、10 个类型汇总和 391 条子测试、failed 输出、参数、版本、优化等级及哈希；该轮通过后才进入下一轮。三轮均通过，没有失败重跑、替换或删除样本。

原始报告中的 clock() 是程序内部 CPU 时间；十个类型汇总相加仅是这些已计时区域的 CPU 时间之和，且源输出保留两位小数。主指标由 report.py 在启动程序前后以 perf_counter_ns 计量，保留纳秒差换算的 wall seconds，包括初始化、检查和输出，不含编译。`/usr/bin/time` 的 user/system 是 make report、Python 和程序整体命令的 CPU 统计，不能当作 benchmark 单独的 CPU 时间。三类指标的范围不同，不混合计算加速比。

## Write-up 5：正式数据与性能分析

### 原始数据及统计方法

性能数据唯一来源为 [24 条正式 CSV](results/processed/formal-20261123T105321/benchmark-results.csv) 及同目录 JSON；逐条原始文件位于 [正式数据目录](results/raw/formal-20261123T105321/)。冒烟和预运行数据不参与表格、统计或图表。下表按实际执行顺序列出全部观测，没有选择最快值。

| 轮 | 配置 | wall time / s | 内部 clock 合计 / s | 验证 |
|---|---|---|---|---|
| 1 | gcc-O3 | 4.827636228 | 4.83 | PASS |
| 1 | clang-O1 | 8.246989786 | 8.18 | PASS |
| 1 | gcc-O2 | 7.600520749 | 7.55 | PASS |
| 1 | gcc-O0 | 36.106835415 | 36.08 | PASS |
| 1 | clang-O0 | 53.095803072 | 53.04 | PASS |
| 1 | clang-O2 | 4.824388245 | 4.8 | PASS |
| 1 | gcc-O1 | 9.345443017 | 9.3 | PASS |
| 1 | clang-O3 | 5.230066035 | 5.21 | PASS |
| 2 | gcc-O2 | 8.393872766 | 8.32 | PASS |
| 2 | clang-O3 | 5.43192145 | 5.4 | PASS |
| 2 | gcc-O3 | 4.680141174 | 4.68 | PASS |
| 2 | clang-O0 | 51.001800855 | 50.94 | PASS |
| 2 | gcc-O0 | 36.933520181 | 36.9 | PASS |
| 2 | gcc-O1 | 9.1418389 | 9.120000000000001 | PASS |
| 2 | clang-O1 | 8.490015427 | 8.47 | PASS |
| 2 | clang-O2 | 4.876258554 | 4.83 | PASS |
| 3 | clang-O3 | 5.132944126 | 5.08 | PASS |
| 3 | gcc-O3 | 4.878602629 | 4.81 | PASS |
| 3 | gcc-O1 | 9.289430385 | 9.21 | PASS |
| 3 | gcc-O2 | 7.98677821 | 7.9399999999999995 | PASS |
| 3 | clang-O2 | 4.92371732 | 4.91 | PASS |
| 3 | gcc-O0 | 37.144426513 | 37.06 | PASS |
| 3 | clang-O1 | 8.698941209 | 8.65 | PASS |
| 3 | clang-O0 | 53.949612425 | 53.89 | PASS |


每组 n=3，均值为 Σt/3，中位数为排序后的中间值，样本标准差 s=√(Σ(t−均值)²/(3−1))，CV=100s/均值。保留的完整精度见 [独立重算结果](results/processed/formal-20261123T105321/analysis/statistics.json)。

| 配置 | 第1轮 / s | 第2轮 / s | 第3轮 / s | 均值 / s | 中位数 / s | 样本标准差 / s | CV / % | 最小 / s | 最大 / s |
|---|---|---|---|---|---|---|---|---|---|
| gcc-O0 | 36.106835415 | 36.933520181 | 37.144426513 | 36.728260703 | 36.933520181 | 0.548404423 | 1.493 | 36.106835415 | 37.144426513 |
| gcc-O1 | 9.345443017 | 9.141838900 | 9.289430385 | 9.258904101 | 9.289430385 | 0.105178656 | 1.136 | 9.141838900 | 9.345443017 |
| gcc-O2 | 7.600520749 | 8.393872766 | 7.986778210 | 7.993723908 | 7.986778210 | 0.396721612 | 4.963 | 7.600520749 | 8.393872766 |
| gcc-O3 | 4.827636228 | 4.680141174 | 4.878602629 | 4.795460010 | 4.827636228 | 0.103069001 | 2.149 | 4.680141174 | 4.878602629 |
| clang-O0 | 53.095803072 | 51.001800855 | 53.949612425 | 52.682405451 | 53.095803072 | 1.516763481 | 2.879 | 51.001800855 | 53.949612425 |
| clang-O1 | 8.246989786 | 8.490015427 | 8.698941209 | 8.478648807 | 8.490015427 | 0.226190014 | 2.668 | 8.246989786 | 8.698941209 |
| clang-O2 | 4.824388245 | 4.876258554 | 4.923717320 | 4.874788040 | 4.876258554 | 0.049680862 | 1.019 | 4.824388245 | 4.923717320 |
| clang-O3 | 5.230066035 | 5.431921450 | 5.132944126 | 5.264977204 | 5.230066035 | 0.152515417 | 2.897 | 5.132944126 | 5.431921450 |


![平均运行时间与样本标准差](figures/runtime-comparison.png)

![三轮原始运行时间](figures/runtime-variation.png)

CV 范围约 1.019%–4.963%，GCC O2 的相对波动最大。所有样本保留；CV 不是异常值删除规则，也不能凭三次观测宣称已证明统计显著性。各轮负载快照保存在原始记录中，没有通过挑选某轮来形成结论。

### 相对运行性能

时间下降定义为 100×(1−比较配置均值/基准均值)，负值表示比较配置耗时增加；加速比为基准均值/比较均值。文件大小变化采用比较/基准−1。

| 基准 → 比较 | 时间下降 / % | 加速比（基准/比较） | ELF 大小变化 / % |
|---|---|---|---|
| gcc-O2 → gcc-O3 | 40.010 | 1.6669 | +130.671 |
| clang-O2 → clang-O3 | -8.004 | 0.9259 | +0.479 |
| gcc-O0 → clang-O0 | -43.438 | 0.6972 | -3.684 |
| gcc-O1 → clang-O1 | 8.427 | 1.0920 | +7.786 |
| gcc-O2 → clang-O2 | 39.017 | 1.6398 | +94.049 |
| gcc-O3 → clang-O3 | -9.791 | 0.9108 | -15.473 |


在本输入和环境下，GCC O3 相对 O2 平均耗时下降 40.010%；Clang O3 相对 O2 则增加 8.004%，三个轮次均保持相同方向。同等级比较中，Clang 相对 GCC 的平均耗时在 O0 增加 43.438%，在 O1 下降 8.427%，在 O2 下降 39.017%，在 O3 增加 9.791%。因此编译器的相对排序依赖优化等级，不能归纳为某个编译器普遍占优。

八配置中观察到的最低均值为 GCC O3 的 4.795460010 s，其次为 Clang O2 的 4.874788040 s，均值差约 1.63%（以 Clang O2 为基准）。这只是本次小样本的描述，不能据此断言两者具有稳定的普遍性能差距。

### 可执行文件大小

下表完整 ELF 大小来自 stat；text/data/bss 来自 GNU size。GNU size 的 text 是只读代码与相关只读内容的汇总，不等同于 ELF 的 `.text` 指令节，故另列 readelf 的实际 `.text`。bss 占用运行时零初始化空间，通常不以等量字节存储于文件；符号表、节头、对齐等也使 ELF 文件大小不等于三者相加。同配置三轮二进制 SHA256 相同，文件大小相同。

| 配置 | 完整 ELF / B | GNU text / B | data / B | bss / B | 实际 .text / B |
|---|---|---|---|---|---|
| gcc-O0 | 792104 | 632028 | 1024 | 400 | 545891 |
| gcc-O1 | 610048 | 482776 | 952 | 400 | 393409 |
| gcc-O2 | 406400 | 341072 | 960 | 400 | 290969 |
| gcc-O3 | 937448 | 862986 | 968 | 400 | 804058 |
| clang-O0 | 762920 | 591626 | 1024 | 120 | 508594 |
| clang-O1 | 657544 | 554222 | 936 | 120 | 477530 |
| clang-O2 | 788616 | 684308 | 936 | 120 | 607844 |
| clang-O3 | 792392 | 689240 | 936 | 120 | 612980 |


![完整 ELF 与 GNU size text](figures/binary-size-comparison.png)

![运行时间与文件大小的取舍](figures/runtime-size-tradeoff.png)

GCC O2 的 ELF 最小，为 406400 B；O3 为 937448 B，增加 130.671%。Clang O2/O3 分别为 788616/792392 B，仅增加 3776 B（0.479%），但 O3 的 GNU text 增加 4932 B。总文件与 text 增量不同进一步说明不能用文件字节数替代机器码分析。GCC O1 比 O0 同时更小更快，而 O3 比 O2 更大更快，说明大小与时间不具有单调关系。

### 机器码证据与三种重点现象

用 objdump、nm、readelf 只读分析正式 binary；同配置三轮哈希相同，故展示第一轮即可。完整输出、工具版本及输入哈希见 [inspection-metadata.json](evidence/analysis/inspection-metadata.json) 与八个配置的 instructions.txt / symbols.txt / sections.txt。下表简称到完整 C++ 符号的映射见 [assembly-summary.json](evidence/analysis/assembly-summary.json)。符号长度和静态指令数不是运行时执行次数。

| 配置 | 函数（简称） | 起始地址 | 符号长度 / B |
|---|---|---|---|
| gcc-O2 | uint8/accumulate4 wrapper | 0x0000000000030280 | 558 |
| gcc-O2 | uint8/accumulate7/uint64 | 0x0000000000035180 | 612 |
| gcc-O2 | TestOneType<int8> | 0x00000000000392c0 | 1373 |
| gcc-O2 | TestOneType<int32> | 0x0000000000045bc0 | 1389 |
| gcc-O3 | TestOneType<int32> | 0x00000000000aaf10 | 1268 |
| gcc-O3 | uint8/accumulate7/uint64 | 0x000000000001ada0 | 5221 |
| gcc-O3 | uint8/accumulate4 wrapper | 0x00000000000af860 | 8868 |
| gcc-O3 | TestOneType<int8> | 0x00000000000b79c0 | 61434 |
| clang-O2 | uint8/accumulate7/uint64 | 0x000000000002ca80 | 894 |
| clang-O2 | uint8/accumulate4 wrapper | 0x0000000000022970 | 1139 |
| clang-O2 | TestOneType<int8> | 0x0000000000003000 | 4079 |
| clang-O2 | TestOneType<int32> | 0x00000000000070a0 | 4186 |
| clang-O3 | uint8/accumulate7/uint64 | 0x000000000002ac30 | 772 |
| clang-O3 | uint8/accumulate4 wrapper | 0x0000000000021730 | 1139 |
| clang-O3 | TestOneType<int8> | 0x0000000000003010 | 4271 |
| clang-O3 | TestOneType<int32> | 0x00000000000073b0 | 4367 |


**现象 A：GCC O3 的加速伴随明显代码扩张。** TestOneType&lt;signed char&gt; 的符号由 1373 B 增至 61434 B；accumulate4 的 uint8 包装器由 558 B 增至 8868 B。O2 包装器主要调用各个 test_accumulate 特化，O3 包装器中出现大量内联计算、packed 整数指令与更大的栈帧。不能因为 O2 包装器没有 packed 指令，就推断它调用的所有内核都没有向量化。

针对同一 uint8 输入、uint64 累加的 accumulate7 内核，O2/O3 符号长度为 612/5221 B，说明扩张不只来自函数间的搬移。[GCC O2 聚焦汇编](evidence/analysis/assembly-focus/gcc-O2-byte_unroll4.txt) 与 [O3 汇编](evidence/analysis/assembly-focus/gcc-O3-byte_unroll4.txt) 可逐行比较。源码本身已有展开，编译器还会改变这些循环的内联、向量化与展开策略。

为补充源行证据，在独立目录 `/home/gubingren/a4-stage5-diagnostics-20261123` 进行了四次**仅编译、不执行**的诊断构建，未替换正式二进制。GCC 加入 fopt-info-all 后两个二进制仍与各自正式文件逐字节相同；优化日志明确出现 sum_sequence.cpp 第 565、576 行的 16/8 字节向量化及内联记录，见 [O3 摘录](evidence/analysis/diagnostic-builds/gcc-O3/selected-remarks.txt)。这支持“更积极的内联与循环变换扩大代码并有助于吞吐”的解释，但不能分离每一种变换对整体 40.010% 时间下降的贡献，也没有硬件计数器证明指令缓存或带宽是主要瓶颈。

**现象 B：Clang O2 优于 O3，文件大小接近。** 正式二进制的 int8 std::accumulate 内核中，O2 的 0x124b0 与 O3 的 0x12b70 都存在以下相同的 32 字节步进主体：

```asm
movdqu xmm2, [r15+rax]
paddb  xmm0, xmm2
movdqu xmm2, [r15+rax+0x10]
paddb  xmm1, xmm2
add    rax, 0x20
cmp    r13, rax
jne    loop
```

两者均已向量化，不能将 O3 的回退归因为 O2 独有 SIMD。O2 每次外层重复内的 `test rbp,rbp` 在 O3 中移到外层循环之前，并形成不同的零长度分支路径；函数外围控制流、地址和填充不同。float accumulate1 两级都能看到八条连续标量 addss，证明“展开”和“向量加法”需要区分，O3 并非在所有内核中生成不同的主循环。

证据分别为 [Clang O2 字节累加](evidence/analysis/assembly-focus/clang-O2-byte_std.txt)、[O3 字节累加](evidence/analysis/assembly-focus/clang-O3-byte_std.txt)、[O2 浮点累加](evidence/analysis/assembly-focus/clang-O2-float_scalar.txt)、[O3 浮点累加](evidence/analysis/assembly-focus/clang-O3-float_scalar.txt)。内部按类型汇总的 clock 时间也可用于定位：int8+uint8 组均值从约 1.2833 s 增至 1.6267 s，增加约 0.3433 s；十组内部合计增加约 0.3867 s。它提示回退主要集中在窄整数组，但这些是原始两位小数 CPU 汇总，不是外部 wall time 的严格分解，更不是某个子算法的独立耗时证据。

Clang 的诊断优化记录保存在 evidence/analysis/diagnostic-builds；加入记录选项后的二进制与正式文件 SHA 不同，因此不将诊断报告直接等同于正式执行路径。正式汇编可证实局部布局和控制流变化，却不足以证明某一变化导致 8.004% 整体回退。代码布局、前端取指或其他内核的变化都是待验证解释；没有 Perf 和连续频率记录，本实验保留这一因果问题，而不将其写成确定结论。

**现象 C：低优化等级和高优化等级的相对差异变化。** O0 下两个编译器均保留 accumulate1&lt;int const*,int&gt; 的 operator()，GCC/Clang 的符号长度分别为 81/84 B；外层 test_accumulate 在重复循环中调用它并调用 check_sum。O1 下这些调用对应的独立 operator 符号消失，聚焦函数中可直接看到寄存器累加的循环：GCC 0x25614 处是 add ebx,[rax]、地址递增和比较；Clang 0x4c0d0 处是 add r13d,[r15+rax*4]、下标递增和比较。见 [GCC O0](evidence/analysis/assembly-focus/gcc-O0-int_scalar.txt)、[O1](evidence/analysis/assembly-focus/gcc-O1-int_scalar.txt)、[Clang O0](evidence/analysis/assembly-focus/clang-O0-int_scalar.txt)、[O1](evidence/analysis/assembly-focus/clang-O1-int_scalar.txt)。

由此可确认优化去除了部分抽象调用开销、改变了循环和寄存器使用；到 O2/O3 又出现不同的模板内联与 SIMD 策略。O0 是各编译器自身的未优化代码生成，不能视为相同机器码的公平成本基线。也不能仅凭这一个 int 内核解释完整程序 O0 的差距。相对排序变化说明优化等级不是跨编译器完全相同的一套变换，更高等级也不保证每个模板集合都更快。

### 局限与结论

每配置仅三次观测，难以可靠估计尾部波动和统计显著性。WSL2 与 Windows 共享宿主资源，运行前后快照无法观察全部瞬时干扰；CPU 温度和频率没有连续记录，未控制或测量所有调度与功耗变化。没有 Perf 硬件计数器，无法将时间差定量归因到 IPC、分支失误或缓存缺失。内部 clock 输出较粗，整个 benchmark wall time 也不能分解为每种实现的独立耗时。均匀数据、小数组及单案例限制了外推范围。

本实验表明，在固定的 sum_sequence 输入和环境中，优化显著改变了运行时间与程序大小，而且编译器间的相对表现依赖优化等级。GCC O3 获得本次最低均值并付出更大的文件体积；Clang O2 在本次数据中快于 O3，说明最大优化等级并非始终最佳选择。实际汇编支持内联、循环和 SIMD 策略存在差别，但无法把所有整体差异唯一归因于某一种优化。结论适用于本次数据，不代表 GCC 或 Clang 对所有程序的优劣。

## 复现与材料入口

分析可在含 Python 3、matplotlib 和中文字体的环境中运行 `python3 -B scripts/plot_final.py`；它只读取现有正式记录，不编译或运行 benchmark。原始数据不覆盖，新增统计位于 processed/formal-20261123T105321/analysis。独立审核入口为审核包根目录的 verify_stage5.py，检查 SHA256、24 组二进制与记录、CSV/JSON 一致性及独立统计。四张图来自同一组 24 条数据，均值图误差线为样本标准差而非置信区间。
