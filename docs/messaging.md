# 订单领域事件与异步通知

## 场景与边界

订单创建后生成站内通知。商品占用仍通过原有 OpenFeign 同步调用完成；通知不参与订单成功条件。
生产者 `services/order-service` 在本地订单事务提交后发送 `OrderCreated`，消费者
`services/notification-service` 在期末隔离部署中把通知写入独立 MySQL `trade_notification`，数据通过独立命名卷持久化。该部署的五个业务服务分别使用各自的 MySQL，详见[数据库边界](final-database-boundaries.md)。
本示例没有实际发送短信或邮件。

```mermaid
sequenceDiagram
    participant Buyer as 买家
    participant Gateway as API Gateway
    participant Order as order-service
    participant Product as product-service
    participant MQ as RabbitMQ
    participant Notice as notification-service
    Buyer->>Gateway: POST /api/orders + JWT
    Gateway->>Order: 已验证的买家身份
    Order->>Product: Feign 占用商品（同步）
    Product-->>Order: RESERVED
    Order->>Order: 保存订单并提交事务
    Order->>MQ: OrderCreated JSON
    Order-->>Buyer: 201，订单已创建
    MQ->>Notice: order.created
    Notice->>Notice: 按 eventId 去重、保存站内通知
    Buyer->>Gateway: GET /api/notifications/orders/{orderId}
    Gateway->>Notice: 验证后的身份
    Notice-->>Buyer: 通知 JSON 数组
```

## 消息契约

| 项目 | 值 |
|---|---|
| 事件名称 | OrderCreated |
| 生产者 | order-service / OrderEventPublisher |
| 消费者 | notification-service / NotificationListener |
| Exchange | trade.order.events（durable direct） |
| Routing Key | order.created |
| Queue | trade.notification.order-created（durable） |
| 死信 Exchange | trade.order.dlx（direct） |
| 死信 Routing Key | failed |
| 死信 Queue | trade.notification.order-created.dead |

消息 JSON 示例（示例 UUID，不含密码和 Token）：

```json
{
  "eventId": "11111111-1111-4111-8111-111111111111",
  "eventType": "OrderCreated",
  "schemaVersion": 1,
  "occurredAt": "2026-12-01T00:00:00Z",
  "orderId": "22222222-2222-4222-8222-222222222222",
  "buyerId": "33333333-3333-4333-8333-333333333333",
  "productId": "44444444-4444-4444-8444-444444444444",
  "productTitle": "二手教材",
  "amount": 25.50
}
```

eventId 是通知去重主键；重复投递必须沿用原 eventId。时间为 UTC ISO-8601，金额来自已保存订单。
消费者检查版本、事件类型、UUID、时间和业务字段；仅接受 schemaVersion=1。

## 失败处理与限制

- `@TransactionalEventListener(AFTER_COMMIT)` 避免本地事务回滚时发布成功事件。
- 发送异常记录 `SEND_FAILED` 和事件/订单 ID，已提交订单不会被错误描述为回滚。
- 消费端异常向外抛出，最多尝试 3 次；失败后拒绝重新入队，进入死信队列并留下错误日志。
- eventId 数据库主键与重复检查防止同一事件产生多条通知；其他数据库错误不会当成成功吞掉。
- 队列、Exchange 和消息采用持久化，正常消费者停机后可继续处理积压消息。
- **没有实现 Outbox、自动补发或端到端恰好一次投递。** 数据库提交与发送之间进程退出可能丢消息；
  `SENT` 表示客户端发送调用返回，不单独等同于 broker confirm。完整成功以消费者日志及通知落库为准。
- 网络超时后的写入结果可能未知；验证脚本不会自动重发下单 POST。
- 死信仅保存待检查，不自动重放；错误消息应修复原因后由维护者决定是否重放。

## 启动与验证

期末使用 README 的五库 Compose 启动方式，项目名为 `cyy-trade-handoff-check`。在 Windows PowerShell 验证。

```powershell
$env:MESSAGE_TEST_ENV = 'handoff'
python scripts/message-test.py
```

也可在不设置模式的情况下使用 `$env:COMPOSE_PROJECT = 'cyy-trade-handoff-check'`。脚本核对网关 8088、RabbitMQ 管理端口 15682 与目标容器的 Compose 项目标签，再暂停并恢复同一个通知容器。旧模式 `dev` 和 `test` 仍对应各自原有的部署，下面是历史启动方式。

需要 Docker Compose、JDK 25、Maven、Python 3 和 Bash。全部命令从仓库根目录执行。
按 README 复制 `.env.example` 到 `.env`，填写本地密码；`RABBITMQ_USER` 建议 trade，
`RABBITMQ_PASSWORD` 自行设置。已有 RabbitMQ 数据卷的账号不会因环境变量修改而自动重置。

```bash
bash scripts/start-week11.sh dev
bash scripts/message-test.sh
```

启动脚本沿用第十周 Nacos 配置初始化（已有配置不覆盖），再构建/启动相关服务。
已完成构建时可用 `SKIP_BUILD=1 bash scripts/start-week11.sh dev`。
若旧配置关闭了下单，应先在 Nacos 恢复 `trade.orders.enabled: true`；脚本不会擅自修改业务开关。

管理界面：`http://localhost:15672`。账号来自本地 `.env`，截图勿包含密码。
网关：`http://localhost:8080`；通知服务和 AMQP 端口不映射到宿主机。
请求通知接口必须携带 JWT，网关覆盖客户端身份头，消费者只允许买家读取自己的通知或管理员按订单查询。
网络内部互信沿用现有课程部署，尚未增加服务间独立身份认证。

```bash
docker compose logs --no-color --since 10m order-service notification-service
```

脚本步骤：
1. 登录并读取买家现有通知；未登录访问返回 401。
2. 停止消费者，创建新商品与订单，确认 201 和业务队列中的待消费消息。
3. `finally` 恢复消费者，轮询新订单通知；核对 eventId、orderId、buyerId 和标题。
4. 匹配生产者 `SENT` 与消费者 `CONSUMED` 日志；其他买家伪造身份读取返回 403。
5. 重投同一事件，等待 `DUPLICATE` 日志并确认仍只有一条通知。
6. 投递一条无效 JSON 业务消息，确认死信队列数量增加。

成功返回 0；断言、HTTP、Docker 或消息验证失败返回非零。每次使用新商品，可重复运行。
每次成功会增加一笔订单、一条通知和一条死信示例，不清空原有业务数据。验证期间消费者会短暂暂停，
测试应在本地实验环境执行。若外部强制终止 Python 进程，以 README 中同一隔离项目的 Compose 参数执行 `docker compose @files start notification-service` 恢复消费者。

第十一周历史 test 模式使用 `cyy-trade-test`，RabbitMQ 管理端口同样为 15682。请在其独立环境执行以下命令。
```bash
bash scripts/start-week11.sh test
MESSAGE_TEST_ENV=test bash scripts/message-test.sh
```

## 截图与证据

使用真实 VS Code、终端或 RabbitMQ 页面截图，保存到 `docs/homework/week-11/screenshots/`。
发送/消费日志与异步 API 通知结果属于两类证据；队列截图可作为第三类补充。
本周实际执行结果及截图索引见 [第十一周记录](homework/week-11/index.md)。
