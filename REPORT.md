## 1
我们先阐述一个事实，coroutine_context中caller_registers[(int)Registers::RegisterCount]存储主线程的寄存器
coroutine_context中callee_registers[(int)Registers::RegisterCount]存储协程的寄存器
* ### 添加代码
```
common.h
void yield() {
  if (!g_pool->is_parallel) {
    auto context = g_pool->coroutines[g_pool->context_id];
    coroutine_switch(context->callee_registers, context->caller_registers); //添加的代码，通过保存当前协程的上下文，将寄存器恢复为主线程的上下文实现将控制权从当前协程交给主进程（调度器）
  }
}
```
```
context.h
virtual void resume() {
    coroutine_switch(this->caller_registers,  this->callee_registers);
//添加的代码，通过保存主进程的上下文（寄存器状态），将寄存器恢复为协程的上下文实现将控制权从主进程（调度器）切换回协程
  }
```
```
coroutine_pool.h
 void serial_execute_all() {
    is_parallel = false;
    g_pool = this;
    while(true)//通过轮询，只有pool中所有协程都已完成时退出循环
    {
      bool all_finished = true;//是否所有协程都结束
      for (int i=0; i<coroutines.size();i++)//查找未完成的协程
      {

        auto context = coroutines[i];
        if(!context->finished)
        {
          all_finished = false;
          this->context_id = i; //更新context_id
          context->resume();//继续执行该协程

        }
      }
      if(all_finished)
      {
        break;
      }
    }
    for (auto context : coroutines) {
      delete context;
    }
    coroutines.clear();
  }


```
```
context.S
.global coroutine_switch
coroutine_switch:
    # TODO: Task 1
    # 保存 callee-saved 寄存器到 %rdi 指向的上下文
    # 保存的上下文中 rip 指向 ret 指令的地址（.coroutine_ret）

    # 从 %rsi 指向的上下文恢复 callee-saved 寄存器
    # 最后 jmpq 到上下文保存的 rip
    movq %rsp,  64(%rdi)    //保存 callee-saved 寄存器到 %rdi 指向的上下文
    movq %rbx,  72(%rdi)
    movq %rbp,  80(%rdi)
    movq %r12,  88(%rdi)
    movq %r13,  96(%rdi)
    movq %r14,  104(%rdi)
    movq %r15,  112(%rdi)
    leaq .coroutine_ret(%rip),  %rax //把一个ret的地址压到保存的%rip中，使得下次切换后执行对应的下一条代码
    movq %rax,  120(%rdi)//从stored的寄存器上下文恢复callee-saved寄存器
    movq 64(%rsi),  %rsp
    movq 72(%rsi),  %rbx
    movq 80(%rsi),  %rbp
    movq 88(%rsi),  %r12
    movq 96(%rsi),  %r13
    movq 104(%rsi), %r14
    movq 112(%rsi), %r15
    movq 120(%rsi), %rax  //由于%rip不能用movq直接写入，所以我们用%rax寄存器进行周转，并直接jmpq
    jmpq *%rax


.coroutine_ret:
    ret
```
* ### 分析代码
```
uint64_t rsp = (uint64_t)&stack[stack_size - 1];
    rsp = rsp - (rsp & 0xF);//16进制对齐

    void coroutine_main(struct basic_context * context);//声明coroutine_main函数

    callee_registers[(int)Registers::RSP] = rsp;
    // 协程入口是 coroutine_entry
    callee_registers[(int)Registers::RIP] = (uint64_t)coroutine_entry;
    // 设置 r12 寄存器为 coroutine_main 的地址
    callee_registers[(int)Registers::R12] = (uint64_t)coroutine_main;
    // 设置 r13 寄存器，用于 coroutine_main 的参数
    callee_registers[(int)Registers::R13] = (uint64_t)this;
  
```
*   **16 字节对齐 (16-byte Alignment)**：
    *   **代码逻辑**：`rsp & 0xF` 计算出地址的低 4 位（即地址除以 16 的余数）。`rsp - (rsp & 0xF)` 将低 4 位清零，相当于将地址**向下取整**到最近的 16 的倍数。 因为Linux/Unix 下的 x86-64 函数调用标准（ABI）强制规定：在执行 `CALL` 指令进入函数之前，栈指针 `%rsp` 必须是 16 字节对齐的。
    callee_registers维护协程的寄存器状态，
    `callee_registers[(int)Registers::RSP] = rsp;`
    将计算好并对齐的栈地址存入。协程拥有了独立的栈帧，不会干扰主线程或其他协程。
   ` callee_registers[(int)Registers::RIP] = (uint64_t)coroutine_entry;`

    将`rip`设置为 `coroutine_entry`的地址
    ```
    coroutine_entry:
    movq %r13, %rdi
    callq *%r12
    ```
    这位一个协程刚开始运行时执行的函数，%r13和%r12的含义如下
 `callee_registers[(int)Registers::R13] = (uint64_t)this;`
  将协程对象指针this存在r13
  `    callee_registers[(int)Registers::R12] = (uint64_t)coroutine_main;`
将coroutine_main函数地址存在r13
我们回过头重新理解coroutine_entry
实际上coroutine_entry执行coroutine_main(this)

```
void coroutine_main(struct basic_context *context) {
  context->run();//执行用户传入的函数f(args)
  context->finished = true;//标记协程结束
  coroutine_switch(context->callee_registers, context->caller_registers);//协程交出控制权，回到主线程

  // unreachable
  assert(false);
}
```
    
## 2
* ### 添加代码
```
common.h
void sleep(uint64_t ms) {
  if (g_pool->is_parallel) {
    auto cur = get_time();
    while (
        std::chrono::duration_cast<std::chrono::milliseconds>(get_time() - cur)
            .count() < ms)
      ;
  } else {
    // 从 g_pool 中获取当前协程状态
    auto context = g_pool->coroutines[g_pool->context_id];
    // 获取当前时间，更新 ready_func
    auto start_time = get_time();
    context->ready = false;
    // ready_func：检查当前时间，如果已经超时，则返回 true
   context->ready_func = [start_time, ms]() -> bool {
      auto now = get_time();
      auto duration = std::chrono::duration_cast<std::chrono::milliseconds>(now - start_time).count();
      return duration >= ms;
    };
    // 调用 coroutine_switch 切换到 coroutine_pool 上下文
    coroutine_switch(context->callee_registers,  context->caller_registers);
  }
}
```
添加了sleep中else部分，即协程sleep的实现
实现方式为用start_time记录当前时间，将context->ready设定为false，并用lambda函数的方式赋值函数ready_func
ready_func的功能为
判断当前时间与start_time的间隔即运行时间是否超过ms，return 对应的bool值
最后调用coroutine_switch 切换到 coroutine_pool 上下文
```
coroutine_pool.h
 void serial_execute_all() {
    is_parallel = false;
    g_pool = this;
    while(true)
    {
      bool all_finished = true;//是否所有协程都结束
      for (int i=0; i<coroutines.size();i++)
      {
        auto context = coroutines[i];
        if(context->finished)
        continue;
        all_finished=false;

        if(!context->ready)
        {
          if(context->ready_func())
          {
            context->ready=true;
          }
        }

        if(context->ready)
        {
          this->context_id = i;

          context->resume();

        }
      }

      if(all_finished)
      {
        break;
      }
    }
    for (auto context : coroutines) {
      delete context;
    }
    coroutines.clear();
  }
```
serial_execute_all()进行了部分调整
与Task1中实现的区别为在轮询到一个未finished的线程时还回去判断是否ready，若!ready，则调用ready_func并按sleep时间是否足够更新ready的值，若ready则恢复这个协程的运行
### 用输入1,3,4,5,2演示按时间线协程的运行情况
![chart](./sleep_sort_custom.png)
图片用matplotlib生成，代码见./chart.py
* ### 更高效的实现机制
1.  **分离队列**：
    *   **就绪队列 (Ready Queue)**：存放当前可以直接运行的协程（`ready == true`）。
    *   **休眠队列 (Sleep Queue)**：存放正在 sleep 的协程。这是一个 **最小堆**，按“唤醒时间戳”排序，堆顶永远是最早需要唤醒的那个协程。

2.  **调度逻辑**：
    *   查看休眠队列的堆顶。如果 `当前时间 >= 堆顶时间`，将堆顶协程弹出，加入就绪队列（标记为 ready）。重复此步直到堆顶未超时。
    *   遍历就绪队列，执行协程。
    *   如果就绪队列为空（没活干），且休眠队列不为空（都在sleep）：
        *   计算 `Δt = 堆顶唤醒时间 - 当前时间`。
        *   调用系统级休眠 `std::this_thread::sleep_for(Δt)`。
## 3
添加代码
```
    if(16<size&&size<50000000)
    {
    __builtin_prefetch(&table[probe], 0, 1);
    yield();
    }
```       
主要思路为coroutine batched将询问分成几个batch，在一次询问中当计算出中间位置的索引时，不去立即访问它，而是用__buitin_prefetch让操作系统将数据从内存中拉倒缓存里，此时通过yield()让出控制权，使cpu处理下一个batch中的询问
而
```
 if(16<size&&size<50000000)
```
的作用为当size很大时，二分查找的次数很少，被查找的节点被查询次数频繁，属于hot状态，在后续查找时已经在cache中，无需异步直接读取即可。
当size很小时，由于一次读取会从内存中读取一个cache line，在上一步读取中已经进入cache，无需异步，直接读取即可
* 效果展示

```
10 Batch
(base) zbz0130@localhost:/mnt/d/C++/code1/coroutinelab$ ./bin/binary_search -l 32 -b 10
Size: 4294967296
Loops: 1000000
Batch size: 10
Initialization done
naive: 913.55 ns per search, 28.55 ns per access
coroutine batched: 829.79 ns per search, 25.93 ns per access
```
```
16 Batch
(base) zbz0130@localhost:/mnt/d/C++/code1/coroutinelab$ ./bin/binary_search -l 32 -b 16
Size: 4294967296
Loops: 1000000
Batch size: 10
Initialization done
naive: 833.30 ns per search, 26.04 ns per access
coroutine batched: 832.32 ns per search, 26.01 ns per access
```
```
32 Batch
(base) zbz0130@localhost:/mnt/d/C++/code1/coroutinelab$ ./bin/binary_search -l 32 -b 32
Size: 4294967296
Loops: 1000000
Batch size: 32
Initialization done
naive: 739.53 ns per search, 23.11 ns per access
coroutine batched: 1519.13 ns per search, 47.47 ns per access
```
经过尝试，10Batch效果最好，节约了9.2%的时间，16Batch的优化效果微乎其微，Batch更小更大时均表现为负优化
这是因为Batch太多时yield()和resume()需要保存恢复8个寄存器，并进行函数跳转，时间成本高，且batch多了后肯能把前面协程读取的数据挤出cache，导致效率变差
而Batch过少一轮切换后可能仍在等待数据，优化效果不明显而切换成本使效果变差，形成负优化
Size越大效果越好，这是因为Size过小缓存可存取所有数据，异步的方法没有收益

---
  * * 在完成lab的过程中查找知乎学习到进程、线程、协程的概念和区别，以及学习到协程的实现思路。
    * 阅读参考文献Interleaving with coroutines: a practical approach for robust index joins
     * 在实现的过程中遇到报错在自己无法解决时用ai帮忙分析。
---

* 总结和感想
真正动手自己实现协程后对进程、线程、协程的概念更加清楚，完成Task1后彻底理解如何通过恢复保存寄存器来实现协程间的切换，如何通过轮询运行所有的协程。Task2教会我如何实现sleep()和yield(),task3让我学习到协程的实际应用，以及我们设置参数要平衡协程切换的代价和数据读取的代价。
同时通过阅读代码我也学习了很多实现方式，比如context初始化时通过修改%r12,%r13,%rip使第一次控制权交给协程时运行coroutine_main(this)，在这个实现过程中coroutine_entry函数做中转，这种技术另外印象深刻。
同时也锻炼我写系统底层架构代码的能力，在这个过程中我也温习了lambda函数等语法。在完成lab的过程也锻炼我寻找学习资料，运用ai克服问题的能力。