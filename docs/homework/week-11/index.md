# 第十一周：RabbitMQ 订单事件与异步通知

## 设计领域事件

选用订单创建后的站内通知，保留原商品同步占用流程。OrderCreated 由订单服务在事务提交后发布，
通知服务独立消费，买家通过网关读取异步结果。事件字段、JSON 示例、交换机、队列和路由键见
[消息设计](../../messaging.md)。消费者暂时离线不阻止订单保存。

## 集成 RabbitMQ

根目录 compose.yaml 使用 `rabbitmq:4.3.6-management`，管理界面只绑定本机，AMQP 不发布宿主机端口。
生产者、消费者位于 `services/order-service` 和 `services/notification-service`。
业务队列 `trade.notification.order-created`，绑定 `trade.order.events` / `order.created`。
发送失败记录错误；消费最多尝试 3 次，最终失败进入 `trade.notification.order-created.dead`。
eventId 主键避免同事件重复保存通知。

启动：`bash scripts/start-week11.sh dev`。本地 `.env` 提供 RabbitMQ 凭据，不提交 Git。

## 可观察证据

验证脚本输出 RabbitMQ 待消费数量、同事件 ID 的 `SENT`/`CONSUMED` 日志，以及新订单通知 JSON。
先停消费者创建订单，再恢复消费者读到结果，展示实际异步处理。
管理控制台 `http://localhost:15672` 的队列页可看到业务和死信队列。

## 测试

从仓库根目录运行 `bash scripts/message-test.sh`。
脚本创建一次完整发送/消费流程，核对通知落库、权限隔离、重复事件去重和无效事件死信处理。
生产者和消费者还包含消息相关单元测试。结果只在实际运行后更新，不将编译成功等同于消息链路成功。

## 真实截图

以下均为真实 VS Code 窗口截图；日志画面打开的是实际脚本输出文件，不是重新绘制的界面。

1. [生产者代码](screenshots/01-order-publisher.png)：事务提交后发送 JSON，以及发送异常日志。
2. [消费者代码](screenshots/02-notification-consumer.png)：监听、校验、保存、重复事件处理。
3. [消费者离线时订单成功与消息积压](screenshots/03-message-queued.png)：订单 201、业务队列 messages_ready=1。
4. [异步通知及关联日志](screenshots/04-message-consumed.png)：真实通知 JSON、相同 eventId/orderId 的 SENT/CONSUMED、去重、死信验证和 PASS ALL。

第 3、4 张共同提供“服务发送/消费日志”与“API 异步结果”两类证据，满足至少两项证据要求。
没有用课堂选课截图代替个人项目截图。

## 限制

没有 Outbox 或自动补发，不承诺数据库与消息发送原子性。通知是站内数据库记录，不代表真实短信或邮件已送达。
验证会创建真实测试订单，并短暂停止通知服务。作业系统填写草稿仅保存在本地，不随仓库提交。

## 实际验证结果

2026-12-01 实际执行，2026-12-02 整理并检查截图：

- `bash scripts/message-test.sh` 从仓库根目录执行，退出码 0。完整输出见 [message-output.txt](message-output.txt)。
- 停止通知消费者后创建订单返回 201，业务队列待消费消息数为 1；恢复后通知接口返回 200 并读到保存结果。
- 同轮 eventId=`20035409-417a-4cb5-ad02-7f2a26e5cc92`，orderId=`f96c7a29-d298-4bbb-8643-c188a058feba`，两端日志与 API 记录一致。
- 重投同事件，消费者记录 DUPLICATE，数据库结果仍只有一条；无效消息最终进入死信队列。
- 其他买家伪造身份读取通知返回 403，未登录返回 401。
- 订单服务 18 项、通知服务 4 项测试全部通过（其中独立生产者消息测试 2 项、消费者消息测试 4 项）。见 [测试摘要](test-output.txt)。
- 原有 `auth-test.sh` 回归退出码 0，见 [auth-regression.txt](auth-regression.txt)。
- 将 GATEWAY_URL 指向不可连接地址后，消息脚本退出码 1，见 [failure-output.txt](failure-output.txt)，没有错误输出 PASS。

消费者重启期间网关只读查询曾短暂返回 500，脚本保留原始记录并在有限时间内等到实际 200 与正确数据，
没有将这些失败响应当作成功，也没有重发下单 POST。日志中的既有通知数量来自此前验证，脚本以新订单 ID 核对本轮结果。
本轮端到端实测为 dev；test 编排保留独立端口与卷，但本周没有额外启动 test 环境复测。
