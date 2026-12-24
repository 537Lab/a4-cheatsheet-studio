# 计算机网络与分布式系统 · 2 页 A4 三栏高密考场速查卡

:::route 题型速判路由（看到题干关键词立刻定位）
| 题干特征 | 定位方法 | 易错底线 |
| :--- | :--- | :--- |
| 链路吞吐 / 时延带宽积 / ARQ 效率 | 传输时延 $L/R$ + 传播 $d/v$ | 注意单位 `bps` vs `B/s`（×8） |
| 划分子网 / 最长前缀匹配 | 掩码 `32-k` + 广播地址全 1 | 可用主机数 = $2^{32-p}-2$ |
| TCP 窗口 / 慢启动 / 3-DupACK | `cwnd` 与 `ssthresh` 状态机 | 超时 `cwnd=1`；快恢复 `ssthresh/2` |
| 路由表收敛 / 计数无穷大 | DV Bellman-Ford vs LS Dijkstra | 毒性逆转无法解决 3 节点环路 |
| 线性一致性 / 因果序 / 脑裂 | 向量时钟 + Quorum $R+W>N$ | 物理时钟不可直接判因果 |
| 共识 / 选主 / 日志复制 | Raft Term + Majority + Log Matching | Leader 绝不覆盖自身日志 |
:::

## 01 物理与链路层 · 吞吐与差错

:::formula 传播、传输与 ARQ 利用率
- **适用条件**：点对点恒定带宽 $R$（bps）、距离 $d$（m）、传播速率 $v$（m/s）、帧长 $L$（bits）。
- 总时延：$T = d_{proc} + d_{queue} + L/R + d/v$；单程传播 $t_p = d/v$，传输 $t_f = L/R$，归一化 $a = t_p / t_f$。
- 停等协议利用率：$U_{SW} = 1 / (1 + 2a)$；滑动窗口 $W$（GBN/SR）：$U = \min(1, W / (1 + 2a))$。
:::

:::trap 滑动窗口序号空间陷阱
- **GBN（回退 N 步）**：发送窗口 $W_S \le 2^k - 1$，接收窗口 $W_R = 1$（累计确认）。
- **SR（选择重传）**：$W_S + W_R \le 2^k$，对称时 $W_S = W_R \le 2^{k-1}$；超限会导致新旧帧序号混叠。
:::

### 链路访问控制对比

| 协议 | 碰撞处理 | 效率上限 | 适用场景 |
| :--- | :--- | :--- | :--- |
| Pure ALOHA | 任意发，碰撞重传 | $1/(2e) \approx 18.4\%$ | 极轻载无线 |
| Slotted ALOHA | 时隙起点发 | $1/e \approx 36.8\%$ | 时钟同步轻载 |
| CSMA/CD | 载波监听+碰撞检测 | $1/(1+5a)$ | 有线以太网 |
| CSMA/CA | RTS/CTS + NAV + 退避 | 受隐藏终端影响 | 802.11 Wi-Fi |

- **最小帧长约束（CSMA/CD）**：$L_{min} / R \ge 2 \cdot d / v$，确保发送完前能听到最远端碰撞。
- **CRC 多项式**：$r$ 次生成多项式 $G(x)$ 需 $r+1$ 位；数据左移 $r$ 位做模 2 除（无借位异或），余数拼在末尾。

## 02 网络层 · IP / CIDR / 路由

:::formula CIDR 子网划分与聚合
- **符号与前提**：IPv4 32 位，前缀 `/p` 表示高 $p$ 位为网络号，低 $h = 32-p$ 位为主机号；聚合要求连续地址块且对齐 $2^h$ 边界。
- 块大小：$2^{32-p}$；网络地址：主机位全 `0`；广播地址：主机位全 `1`；可用主机：$2^{32-p} - 2$（`/31` 点对点 RFC3021 例外）。
:::

| 前缀 | 掩码末字节 | 总 IP | 可用主机 | 典型用途 |
| :--- | :--- | :---: | :---: | :--- |
| `/24` | `.0` | 256 | 254 | 标准局域网 |
| `/25` | `.128` | 128 | 126 | 二分小网 |
| `/26` | `.192` | 64 | 62 | 四分部门网 |
| `/27` | `.224` | 32 | 30 | 小型子网 |
| `/28` | `.240` | 16 | 14 | 机柜管理网 |
| `/30` | `.252` | 4 | 2 | 路由器点对点 |

:::formula IPv4 分片计算（极高频计算题）
- **适用条件**：MTU 包含 20B 固定 IP 头，每片有效载荷必须是 **8 字节整数倍**（除最后一片）。
- 每片最大数据量：$D_{max} = \lfloor (\text{MTU} - 20) / 8 \rfloor \times 8$。
- 第 $i$ 片（从 0 起）片偏移：`Offset = (i * D_max) / 8`；除末片外 `MF = 1`，末片 `MF = 0`。
:::

```text
# 例：原包总长 4000B（头20 + 数据3980），MTU=1500B
D_max = floor(1480/8)*8 = 1480B
片0: 总长1500, 数据0..1479,    Offset=0,   MF=1
片1: 总长1500, 数据1480..2959, Offset=185, MF=1
片2: 总长1040, 数据2960..3979, Offset=370, MF=0
```

### 路由算法与自治系统

| 协议 | 算法 | 度量 / 作用域 | 收敛与防环 |
| :--- | :--- | :--- | :--- |
| RIP | 距离向量 DV | 跳数（最大 15，16=∞），域内 | 慢收敛，水平分割+毒性逆转 |
| OSPF | 链路状态 LS | 链路带宽代价，域内分区 Area | Dijkstra $O(E \log V)$，洪泛 LSA |
| BGP | 路径向量 PV | AS-PATH + LocalPref，域间 | 路径含自身 AS 即丢弃防环 |

:::trap BGP 选路优先级（从高到低）
1. **Local Preference**（最高，出站策略，仅 AS 内部传播）
2. **最短 AS-PATH**（跨 AS 跳数最少）
3. **热土豆路由**（最近 NEXT-HOP IGP 出口）
4. **MED**（入站建议，仅同邻 AS 比较）→ 最小 Router ID
:::

## 03 传输层 · TCP / UDP / 拥塞控制

:::formula TCP 滑动窗口、RTT 与稳态吞吐
- **适用条件**：连接已建立，MSS 为最大报文段载荷，忽略首部开销。
- 发送上限：`LastByteSent - LastByteAcked <= min(cwnd, rwnd)`。
- Jacobson RTT 估计（经典 $\alpha=0.125, \beta=0.25$）：
  - $\text{EstRTT} = (1-\alpha)\text{EstRTT} + \alpha \cdot \text{SampleRTT}$
  - $\text{DevRTT} = (1-\beta)\text{DevRTT} + \beta|\text{SampleRTT}-\text{EstRTT}|$
  - $\text{Timeout} = \text{EstRTT} + 4 \cdot \text{DevRTT}$（重传样本因 Karn 算法**不计入** SampleRTT）。
- Mathis 稳态吞吐近似：$T \approx 1.22 \cdot \text{MSS} / (\text{RTT} \cdot \sqrt{L})$（$L$ 为丢包率）。
:::

### TCP 拥塞控制状态转移（Reno vs Tahoe）

| 事件 | TCP Tahoe | TCP Reno（默认考点） |
| :--- | :--- | :--- |
| 慢启动收新 ACK | `cwnd += 1 MSS`（每 RTT 翻倍） | 同左，达 `ssthresh` 转拥塞避免 |
| 拥塞避免收新 ACK | `cwnd += MSS/cwnd`（每 RTT +1） | 同左（AIMD 线性增） |
| **3 次冗余 ACK** | `ssthresh = cwnd/2; cwnd = 1` | `ssthresh = cwnd/2; cwnd = ssthresh`（快恢复） |
| **超时 Timeout** | `ssthresh = cwnd/2; cwnd = 1` | `ssthresh = cwnd/2; cwnd = 1`（重进慢启动） |

:::trap TCP 三次握手与四次挥手边界
:::exchange
客户端 <-> 服务端
-> SYN，seq=x
<- SYN+ACK，seq=y，ack=x+1
-> ACK，seq=x+1，ack=y+1
:::
- **SYN / FIN 各消耗 1 个序号**（即使数据长度为 0）；纯 ACK 不消耗序号。
- 主动关闭方最后进 **`TIME_WAIT`（持续 2 MSL）**：① 保证最后一个 ACK 丢失时能响应重传 FIN；② 让本连接残留报文在网络中自然消亡，避免污染同四元组新连接。
- 接收方窗口 `rwnd = 0` 时，发送方启动**持续计时器（Persist Timer）**周期发 1B 零窗探测，防窗口更新 ACK 丢失死锁。
:::

## 04 应用层 · DNS / HTTP / TLS

:::formula HTTP 与 TLS 往返时延（RTT）核算
- **前提**：不计传输时延，设单次往返为 1 RTT，本地 DNS 缓存未命中。
- **非持久 HTTP/1.0**：每个对象 2 RTT（1 TCP + 1 HTTP），串行 $N$ 对象需 $2N$ RTT。
- **持久无流水 HTTP/1.1**：1 TCP + $N$ 请求 = $(N+1)$ RTT；带流水线可压至 $\approx 2$ RTT（受队头阻塞 HOL 限制）。
- **HTTPS（TLS 1.2 vs TLS 1.3）**：TLS 1.2 需 1 TCP + 2 TLS + 1 HTTP = 4 RTT；TLS 1.3 压缩至 1 TCP + 1 TLS + 1 HTTP = 3 RTT（0-RTT 复连可省 1 RTT，但不防重放，仅限幂等请求）。
- **HTTP/3 (QUIC)**：基于 UDP，传输+加密合并 1 RTT，流独立彻底消除传输层队头阻塞。
:::

### DNS 解析与记录类型

| 记录 | 含义 | 常见考法 |
| :--- | :--- | :--- |
| `A` / `AAAA` | 域名 → IPv4 / IPv6 | 最终主机地址 |
| `NS` | 权威域名服务器名称 | 迭代查询下跳指引 |
| `CNAME` | 别名 → 规范域名 | CDN 调度核心 |
| `MX` | 邮件服务器规范名 | 需二次查对应 `A` 记录 |

- **递归 vs 迭代**：主机到本地 DNS 多为**递归**；本地 DNS 到根/TLD/权威服务器多为**迭代**。

## 05 分布式时间、快照与一致性

:::formula Lamport 逻辑时钟与向量时钟
- **适用条件**：异步消息传递系统，进程间无共享全局物理时钟。
- **Lamport 规则**：本地事件 $C_i \leftarrow C_i + 1$；发消息带 $t = C_i$；收消息 $C_j \leftarrow \max(C_j, t) + 1$。
- **单向蕴含**：$a \to b \implies C(a) < C(b)$，但**逆命题不成立**（无法区分并发）。
- **向量时钟充要条件**：$a \to b \iff V(a) < V(b)$（逐分量 $\le$ 且至少一维严格 $<$）；若既不 $V(a) \le V(b)$ 也不 $V(b) \le V(a)$，则 $a \parallel b$（并发）。
:::

:::formula Chandy-Lamport 分布式全局快照
- **适用条件**：**FIFO 有向通道**、无消息丢失、强连通图。
- **步骤**：发起者先记本地状态并向所有出边发 `Marker`；进程首次收 `Marker` 时立刻记本地状态、标该入边通道为空、向所有出边发 `Marker`，并开始记录其余入边在收到各自 `Marker` 前到达的所有在途消息。
- **保证**：得到的是一个**一致割（Consistent Cut）**，绝不会出现“记了收消息却没记发消息”的因果倒置。
:::

### 一致性模型强弱谱系

| 模型 | 核心约束 | 容错/延迟代价 |
| :--- | :--- | :--- |
| 线性一致性 Linearizability | 存在全局实时全序，写完后任意读必见新值 | 强一致，受 CAP 制约，高延迟 |
| 顺序一致性 Sequential | 所有节点见同一全局顺序，保持单进程程序序 | 无需跨节点实时对齐 |
| 因果一致性 Causal | 仅因果相关操作有序，并发写各节点可见不同序 | 分区期间仍可高可用（CA+） |
| 最终一致性 Eventual | 停止写入后副本最终收敛（靠版本向量/CRDT/LWW） | 最低延迟，可能读旧值或写冲突 |

## 06 复制、Quorum 与共识协议（Raft / 2PC）

:::formula Dynamo 风格 Quorum 读写与 CAP 权衡
- **适用条件**：$N$ 副本，写成功需 $W$ 副本确认，读需查 $R$ 副本取最新版本。
- **强读交集条件**：$R + W > N$（保证读集合与最新写集合至少重叠 1 节点）；写写交集防并发覆写需 $W > N/2$。
- **经典配置**：$N=3, W=2, R=2$（容 1 故障）；写优化 $W=1, R=3$；读优化 $W=3, R=1$。
- **CAP 定理**：网络分区（P）在真实分布式系统不可避免，发生分区时只能在 **CP**（拒绝写保一致，如 Raft/ZooKeeper）与 **AP**（继续服务后收敛，如 Dynamo/Cassandra）间二选一。
:::

:::trap 2PC（两阶段提交）致命阻塞点
- 阶段 1（Prepare）：协调者问能否提交，参与者写 WAL 并锁资源后答 `YES`/`NO`。
- 阶段 2（Commit/Abort）：全部 `YES` 才发 `COMMIT`，否则 `ABORT`。
- **致命缺陷**：参与者已答 `YES`（进入 Uncertain 状态）后若**协调者宕机**，参与者既不敢擅自提交也不敢擅自回滚，必须无限期持锁阻塞直到协调者恢复。
:::

### Raft 共识核心安全不变量（对比 Paxos）

| 机制 | Raft 精确规则 | 违背后果 |
| :--- | :--- | :--- |
| 选主投票限制 | 候选人日志必须**至少一样新**（先比最后条目的 Term，同 Term 比长度） | 未包含已提交条目的节点当选 → 丢数据 |
| 提交判定 | Leader 只能通过**当前任期**条目达到多数派来推进 `commitIndex`（Figure 8 陷阱） | 直接按多数派提交旧任期日志可能被新主覆盖 |
| 日志匹配 | 两日志同 index 同 term $\implies$ 内容相同且**此前全部前缀一致** | 保证状态机确定性回放一致 |
| 多数派容错 | 容忍 $f$ 个崩溃节点至少需 $2f + 1$ 节点（拜占庭 PBFT 需 $3f + 1$） | 偶数节点（如 4 节点）容错与 3 节点同为 1 |

```python
# Raft 选主日志新旧比较（决定是否投赞成票）
def log_up_to_date(cand_last_term, cand_last_idx, my_last_term, my_last_idx):
    if cand_last_term != my_last_term:
        return cand_last_term > my_last_term
    return cand_last_idx >= my_last_idx
```

:::trap 分布式高频易混概念急救对比
- **拜占庭故障 vs 崩溃故障**：崩溃故障（Raft/Paxos）仅宕机不作恶，需 $2f+1$；拜占庭（PBFT）含恶意篡改/双重消息，需 $3f+1$（3 轮通信）。
- **FLP 不可能定理**：在**完全异步网络**中，哪怕只有 **1 个节点可能崩溃**，也不存在既确定性又同时满足安全性与活性（终结性）的共识算法。Raft/Paxos 靠**保安全（Safety）、弱同步假设下保活性（Liveness，如随机选举超时）**绕开 FLP。
- **租约（Lease）vs 心跳**：租约依赖有界时钟漂移（物理时间上限），可本地无通信读；若 GC 停顿超过租约长度，旧主仍自以为是主导致脑裂 → 必须配 **Fencing Token（单调递增任期号）** 在存储层拒收旧令牌写入。
:::

## 07 网络安全与密码学速查

| 目标 | 机制 | 典型算法 / 密钥归属 |
| :--- | :--- | :--- |
| 机密性 Confidentiality | 对称加密（数据通道） | AES-GCM、ChaCha20-Poly1305（共享会话密钥） |
| 完整性 + 认证 | MAC / AEAD | HMAC-SHA256、GCM Tag（防篡改与长度扩展） |
| 不可否认性 Non-repudiation | 数字签名 | RSA-PSS / Ed25519（**发方私钥签、公钥验**） |
| 密钥交换 + 前向安全 PFS | 临时椭圆曲线 Diffie-Hellman | **ECDHE**（每次会话临时密钥，长期私钥泄漏不解密历史流量） |

- **证书链校验**：验签名（CA 公钥）→ 验有效期 → 验域名（SAN）→ 验吊销状态（OCSP Stapling）。
- **SYN Flood 防护**：**SYN Cookie**——服务器不在收 SYN 时分配半连接队列内存，而是用密钥哈希 `(源IP, 源端口, 目标IP, 目标端口, 时间戳)` 生成初始序号 `ISN`，仅当收到合法 `ACK = ISN + 1` 时才重建连接态。
