# Nacos 配置与多环境

使用 Nacos Config 集中管理用户和订单两个服务的非敏感业务配置。
命名空间为默认 `public`。服务发现仍用 `PERSONAL_GROUP`，与以下配置 Group 独立。

|环境|Data ID|Group|用途与示例值|
|---|---|---|---|
|dev|user-service-dev.yaml|PERSONAL_CONFIG_dev|本地开发 JWT 有效期 3600 秒|
|dev|order-service-dev.yaml|PERSONAL_CONFIG_dev|本地开发允许下单 true|
|test|user-service-test.yaml|PERSONAL_CONFIG_test|自动验证/演示 JWT 有效期 600 秒|
|test|order-service-test.yaml|PERSONAL_CONFIG_test|自动验证/演示允许下单 true|
|prod|user-service-prod.yaml|PERSONAL_CONFIG_prod|生产配置模板：JWT 有效期 1800 秒|
|prod|order-service-prod.yaml|PERSONAL_CONFIG_prod|生产配置模板：允许下单 true|

`nacos-config/<环境>/` 提供上述 YAML 示例。prod 只提供命名与参数模板，未部署生产环境。
生产应使用独立 Nacos/数据库、独立凭据和网络访问控制，不能直接沿用演示账号与默认权限。

## 环境选择与隔离

两个服务通过 `spring.profiles.active=${APP_ENV:dev}` 选择环境，并导入
`nacos:${spring.application.name}-${spring.profiles.active}.yaml?group=PERSONAL_CONFIG_${spring.profiles.active}&refreshEnabled=true`。
导入不使用 optional，启动前先发布相应环境配置；验证脚本比较远程配置、服务实际值及动态业务结果，不将本地默认值冒充接入证据。

开发项目使用 `cyy-trade-week07`，保留原数据卷；测试使用 `-p cyy-trade-test` 和 `compose.test.yaml`。
Compose 按项目隔离网络、Nacos 卷和三个数据库卷。两个用户实例在各自环境内共享用户库。
dev 网关/Nacos 控制台/API/gRPC 端口为 8080/18080/8848/9848，test 为 8088/18090/8858/9858。
`!override` 需要 Docker Compose 2.24.4 或更高版本。不会打开下游业务宿主机端口。
为便于本机教学，两个部署从同一本地 `.env` 取演示凭据，但不共享数据库数据；生产必须独立密钥。

## 启动和验证

前置：Java 25、Maven、Docker Compose、Python 3 标准库、Bash。
先复制 `.env.example` 为 `.env`，填入数据库和 Nacos 凭据；随机 JWT/演示密码可用
`python scripts/init-week09-env.py` 补齐。不要在终端截图中显示 `.env`。

```bash
bash scripts/start-week10.sh dev
bash scripts/config-test.sh

# 资源不足时先停止 dev，保留所有卷
docker compose stop
bash scripts/start-week10.sh test
APP_ENV=test GATEWAY_URL=http://127.0.0.1:8088 NACOS_CONSOLE_URL=http://127.0.0.1:18090 NACOS_AUTH_URL=http://127.0.0.1:8858 bash scripts/config-test.sh

# 演示结束：停止测试栈，恢复开发栈，不删除卷
docker compose -p cyy-trade-test -f compose.yaml -f compose.test.yaml stop
docker compose up -d
```

首次启动脚本建立两组配置。已有配置默认保留；只有明确提供 `--overwrite` 才会覆盖：
`python scripts/nacos_config.py --environment dev --overwrite`。
可通过 `PYTHON`、`MVN` 指定本机程序位置；已经构建镜像时可使用 `SKIP_BUILD=1`。

## 动态刷新与实际业务

- `JwtService` 使用 `@RefreshScope`。刷新 `jwt.expiration-seconds` 影响之后签发的 JWT；已签发 Token 的过期时间不会被追溯修改。限定 60～86400 秒，错误值不会用于签发。
- `OrderSettings` 使用 `@RefreshScope`。`trade.orders.enabled=false` 时，订单服务在远程调用及保存前返回 503，明确提示由配置暂停下单。已开始的并发请求不保证被中途取消；配置下发到多个实例也不是瞬时原子的。
- `GET /api/users/config` 与 `GET /api/orders/config` 仅管理员可读，返回白名单字段：环境、Data ID、Group、实例、业务参数和 JVM 启动时间；不开放整个 Spring Environment，不返回密钥。
- `scripts/config-test.sh` 通过真实 HTTP 读取两用户实例和订单服务；验证隔离、修改后 JWT 中 exp-iat、网关验签、禁止下单无副作用、恢复下单，以及进程启动时间不变。
- 脚本仅允许 dev/test，读取原配置后在 finally 中恢复原文并检查服务值；失败非零退出。强制杀进程或 Nacos 故障可能使恢复失败，此时应从 Nacos 历史恢复配置。每次成功验证新增一件商品和一笔订单，不清空历史数据。
- 写请求传输失败不自动重试，远程写操作超时可能结果未知。

## 安全配置

真实数据库密码、Nacos 认证凭据、JWT 签名密钥、演示账号密码都只由本地 `.env`/进程环境提供。
`.gitignore` 忽略 `.env` 和 `.env.*`，只允许 `.env.example`；示例为空值或替换提示。
Nacos 示例仅包含过期秒数和业务开关。启动脚本不打印凭据，测试只输出 JWT 有效期，不输出完整 Token。
配置写权限属于管理员，生产必须限制 Nacos 权限及网络访问；本示例仍沿用本地演示的管理员凭据。
