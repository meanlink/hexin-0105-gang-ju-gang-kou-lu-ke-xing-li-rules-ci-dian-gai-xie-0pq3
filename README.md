# 港句 · 港口旅客行李规则词典改写

横沙湾联运组的柜台人员每天接到口语描述，例如“一个折叠车，带到海岛去，十二公斤”。他们需要先核对车是否已经折起来、尺寸用的是什么单位，再确认咨询的是哪家运营商的哪艘船。港句把旅客措辞翻成结构化行李意图。政策依据同一艘船的运营商、辖区和装载条件选择，记录适用于订票的行李批注。

## 运行

在工程目录使用 Python 3.11.2，无需安装第三方包。

```sh
python3 -m unittest
python3 -m app demo
python3 -m app seed
python3 -m app call rewrite-baggage-input --body '{"query":"行李箱 从东码头 到海岛客站 14斤 55×35×22厘米","locale":"zh","counter":"EAST-PIER","sailing":"BOAT-SHUTTLE"}'
docker compose up --build --wait
```

`python3 -m app api` 启动 HTTP 服务。Docker 端口见 [.env.example](.env.example)。通过 `POST /session` 登录，再对 `POST /commands/操作名` 发送 JSON。演示账号 viewer / viewer-demo、operator / operator-demo、admin / admin-demo。部署时设置专用口令和签名密钥。

| 角色 | 可以使用的业务动作 |
|---|---|
| 旅客查询 | 查看班次，查询行李政策并生成短期凭据 |
| 联运柜台 | 录入船班、维护草案措辞、关联凭据和订票 |
| 港口负责人 | 更新辖区和航线，签发规则簿，处理停航与跨辖区约束 |

中文“14 斤”先要求确认标准。示例使用的两种换算分别得到 7,000 克与 8,400 克，因此同一艘船可能给出不同舱位。同行李换到同一码头另一运营商时也要重新查规则。订票人员关联凭据前，系统再次检查航线和规则簿。项目内船名、词条和限额均为虚构实例。

- [计量与行李意图](docs/measurements.md)
- [规则、航线和订票批注](docs/carriage-desk.md)
- [HTTP](docs/http.md)
- [运行](docs/operating.md)
- [持久化](docs/persistence.md)
- [备份恢复](docs/recovery.md)
- [权限](docs/roles.md)

`domain/` 包含领域逻辑及 SQLite 迁移。演示用词和船次在 `fixtures/`，服务由 `app.py` 与 `runtime/` 启动。

MIT 许可，见 [LICENSE](LICENSE)。
