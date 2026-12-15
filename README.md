# Lao A · 短线盘面与盘后复盘

`board/` 是可独立运行的龙虎榜采集器和离线交互页面。`radar/` 是情绪、板块、接力、龙头补跌、竞价与催化研究的程序和可视化模板。两个模块分别标明数据日期。龙虎榜更新不改写历史情绪快照，不发起模型请求。仓库不含用户凭据、原始面板、模型输出或最新交易日快照。

## 运行龙虎榜

Python 3.9 及以上版本，Linux 或 macOS，需要系统时区数据。北京时间 16:30 后运行以下命令。

```sh
python3 -m venv .venv
. .venv/bin/activate
python3 -m pip install -r requirements.txt
python3 -B board/update.py --state state --out public
python3 -B -m unittest discover -s tests
```

打开 `public/龙虎榜.html`。同目录提供逐股、逐榜席位、席位汇总三个 CSV 以及最新成功的 status.json。可将已生成的情绪页面放在同一目录，页面间用相对链接跳转。初次拉取最近 14 个交易日，前四日用于五日观察池预热。随后复用本地归档，并重取最新日以检查迟发数据。用 `--offline` 重建本地归档，用 `--as-of YYYY-MM-DD` 和单独的输出目录回看。在线日历只请求最近 40 个交易日。为防误用，在线模式限制当天 16:30 前发布及写回旧日期。

### 核对方式

- 腾讯上证指数日线确认交易日。东方财富交易公开信息的主榜、买榜、卖榜、机构汇总按交易日获取，最新日另与深交所交易公开信息索引核对总条数。休市、未发布、数据校验失败时保留原报告，详见任务日志。来源接口和字段可能调整，不能保证每次都按时发布。
- 主榜限定 A 股，用证券代码、市场、日期、榜单 ID 关联明细。金额以分核算，CSV 以元列示。买卖榜相同记录按重复次数一一抵消。沪市同一实名营业部的互补单边记录可合并，匿名机构保留原行。买一至买五、卖一至卖五按对应金额降序生成。净额按披露金额作差，未披露一侧为空。
- 同股同日重复原因且单日榜明细和合计相同才合并。累计、未知区间和存在包含关系的投资者分类榜只供逐榜查看。常规榜须与主表核对。机构表如无对应条目会提示并采用席位明细，金额不符时停止发布。没有北交所当日全量索引的独立核验。
- [固定观察组](board/watch.json) 和近五个交易日的东财涨停池、炸板池、上榜股取并集。未上榜保持空值。机构专用不代表可持续追踪的同一个机构。沪股通、深股通分开列示。营业部按披露全名聚合，历史关联取 [Tushare 游资名录公开示例](https://www.tushare.pro/document/2?doc_id=311) 的一部分，存于本地，按周刷新。仅全名和两个显式旧称映射，标签为当期查得的历史线索，不能据此识别账户、判断交易动机或计算真实持仓。标签不是历史时点已知的回测因子。
- 公开来源包括 [东财交易公开信息](https://data.eastmoney.com/stock/tradedetail.html)、[深交所](https://www.szse.cn/)、东财涨停及炸板池、腾讯行情。遵守各数据源许可和使用限制。本工具只供复盘研究。

## 情绪与主题研究

参见 [模块说明](radar/README.md) 和 [统计口径](radar/protocol.md)。计算研究面板需 requirements-research.txt 和各研究数据文件。既有离线分发包可重建历史页面，单独克隆仓库不含该包。可将授权的 radar.json、comment.json、stats.json、robust.json、micro.json、catalyst.json、intraday.json 放入 radar 后执行 `python3 -B radar/build.py public --cached`。研究程序不会因龙虎榜采集而刷新。需要调用中转站时单独设置环境变量，禁止提交密钥。

## 服务器部署

`deploy/` 提供 Ubuntu、systemd 和 Nginx 示例。服务使用非特权账户 ubuntu，代码目录 /home/ubuntu/Lao_A。若使用其他账户或路径，先调整 service 文件。按实际 Python 环境安装 requests，站点目录只放发布页面和导出表，归档目录禁止对外提供。

```sh
sudo install -d -o ubuntu -g ubuntu -m 0700 /var/lib/lao-a
sudo install -d -o ubuntu -g ubuntu -m 0755 /var/www/lao-a
sudo install -m 0644 deploy/lao-a.service deploy/lao-a.timer /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl start lao-a.service
sudo systemctl enable --now lao-a.timer
systemctl list-timers lao-a.timer
sudo journalctl -u lao-a.service -n 20 --no-pager
```

先使用 htpasswd 或其他兼容工具在服务器建立 /etc/nginx/lao-a.htpasswd，采用独立网页密码，仅允许 root 和 Nginx 工作进程读取。将 deploy/lao-a.nginx 放到 Nginx 的 snippets 目录，在现有 HTTPS server 内单独 include 并在配置检查通过后平滑重载。安装实时模块后 /lao-a/ 默认打开短线盘面，龙虎榜独立入口为 /lao-a/龙虎榜.html。先备份现有配置，必要时移除该 include 并重新检查和加载。定时器按上海时间工作日 16:35、17:05、17:35、18:35 重新核对当日数据。程序根据实际交易日跳过休市。服务只执行本地已部署版本，不自动执行远端新增代码。更新时在工作区干净的条件下执行 `git pull --ff-only`，复核变更后再部署。界面测试可用 Playwright 和 Chromium 执行 `node tests/ui.cjs public`，需要两份页面和完整十日样本。

前端依赖 ECharts 5.6 和 Lucide 0.468，许可证保留在 notices 目录。

## 实时首页

`live/` 提供实时首页、分钟采样和独立的研判队列。普通刷新与“同步看板”仅读取服务器快照。页面可见时约每 20 秒读取一次，任务进行中约每 2.5 秒读取一次。“刷新并深度研判”先采集再调用模型，所有登录用户共用额度，每分钟最多一次，每天最多 12 次。调用中转站会产生费用。

- 交易日按北京时间 09:25 至 11:31、13:00 至 15:05 每分钟采样，另在盘前和盘后取样。竞价只使用开盘价代理。腾讯行情的交易日、覆盖率和时钟通过检查后才替换快照。盘前沿用最近已核验收盘，消息另标采集时间。
- 交易日自动研判时间为 08:30、09:25、09:35、10:00、11:30、13:30、14:30、15:05、17:37、21:30。龙虎榜研判会等待 17:35 以后的同步，临近窗口结束沿用已有同日榜或注明缺失。定时任务有执行窗口，缺数据或服务离线时可能跳过。失败保留前次研判。
- 盘中触发包括前十日领涨股跌停、龙头补跌、中军掉队、卡位尝试、高位断板风险、集中炸板和高开回落等。同一节点当天只记首次，事件研判冷却 10 分钟，每天最多 8 次。时间线显示首次观测时间。两次采样之间的瞬时波动可能遗漏。
- 模型固定使用 xixiapi 的 gpt-6.3-astra，传递公开行情与新闻摘要、龙虎榜披露及历史研判摘要。模型输出与规则评分独立。上午预测午收上涨占比，午后预测当日收盘情绪分，盘后预测下一交易日收盘情绪分。以相对预测时基准的变化 ±3 分或 ±3 个百分点划分方向。跨过验证时点才完成的请求丢弃，缺失到期样本不补记命中。记录和证据保存在服务私有目录。
- 近 240 个交易日按 60 日半衰期计算相对位置。盘中参照历史收盘，会有时段偏差。可比股票池和 20 个研究组以导入快照为准，未自动加入后续上市股票。公开榜单和新闻可能延迟或缺失，涨跌幅无法证明资金身份、具体交易动机或消息因果。

## 安装实时服务

需 systemd 支持 LoadCredential，Python 可导入 requests，ubuntu 账户可读代码。将密钥通过私密渠道单独写入 root 所有、权限 0600 的 /etc/lao-a/model.key。初次运行需完整研究目录，含 radar.json、prior.json、wide-tail.csv.gz、long.csv、universe.json 和 cache 中个股数据。基线应对应首个采样交易日的上一个交易日。用下面命令导入，替换研究目录和基线日期。

```sh
python3 -B live/seed.py /path/to/research seed.gz
sudo install -d -o ubuntu -g www-data -m 0700 /var/lib/lao-a-live /var/lib/lao-a-live/daily
sudo install -o ubuntu -g www-data -m 0600 seed.gz /var/lib/lao-a-live/daily/YYYY-MM-DD.json.gz
sudo install -m 0644 deploy/lao-a-live.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now lao-a-live.service
sudo install -m 0644 live/live.html live/live.css live/live.js radar/echarts.min.js /var/www/lao-a/
sudo install -m 0644 deploy/lao-a.nginx /etc/nginx/snippets/lao-a.conf
sudo nginx -t
sudo systemctl reload nginx
```

使用已有 HTTPS 虚拟主机和独立网页认证。新增 9001 入口时，替换 deploy/port.conf.in 的监听地址与证书路径占位符，安装到 /etc/nginx/conf.d/lao-a-port.conf，检查配置后再平滑重载。按访问来源配置云端 TCP 9001 入站。后端仅监听 /run/lao-a-live/app.sock。认证后的 GET /lao-a/api/state 读取状态，POST /lao-a/api/analyze 需同源和 X-Lao-Action 请求头值 review。网页、API 和下载共用认证。保留历史研究页和龙虎榜页。

日常升级从 main 快进拉取，重新安装静态文件、配置和服务单元，重启 lao-a-live，验证 Nginx 配置后加载。无需重复导入基线。收盘基线自动滚动，缺失前一完整交易日时暂停，需恢复相应归档或重新导出基线，避免跨缺口计算。通过 `python3 -B -m unittest discover -s tests` 运行单元测试。

## 网页加载与历史文件

线上从轻量页面开始。龙虎榜定时器使用 board/update.py 的 --web 选项，先发布按内容命名的 history-*.json，再替换当天页面。默认命令仍生成独立离线页面。研究站使用完整离线快照作为输入，可用以下命令生成网页、历史分片和图表资源。

```sh
python3 -B radar/web.py /path/to/完整快照.html /var/www/lao-a
```

发布目录需要配置 deploy/lao-a.nginx 中的登录保护、压缩与私有缓存。实时行情从 api/state 单独获取，页面本身每次重新验证。更新 live.js 和 live.css 时同步更新 live.html 的版本参数。完整离线研究快照保存在网页目录之外，下次构建仍需使用它。发布时保留仍有浏览器会话引用的历史分片。测试拆分加载、快速切换和历史缺失重试可使用 node tests/web.cjs 配合两张线上版页面和配套资源所在的目录。
