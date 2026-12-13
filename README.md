# Synapse

> AI 大模型排行榜 · 本地版

页面入口：http://127.0.0.1:8901/

## 启动

```bash
./start-server.sh
```

本地依赖已安装在 `.venv/`。如需重建：

```bash
python3.13 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

## 数据接口

页面本身不再写入模型快照，全部通过本地服务读取：

- `GET /api/rankings/aa` — Artificial Analysis
- `GET /api/rankings/oc` — OpenCompass
- `GET /api/rankings/hf` — Hugging Face Open LLM Leaderboard
- `GET /api/rankings/lmsys` — LMSYS Arena
- `GET /api/rankings/livebench` — LiveBench
- `GET /api/rankings/superclue` — SuperCLUE

追加 `?refresh=1` 强制刷新。`GET /api/source-config` 返回各源实际抓包地址，`POST /api/source-config` 可保存内置源的抓包地址覆盖。数据会缓存 30 分钟；缓存过期时会立即显示旧数据并在后台更新，不会阻塞页面。远端暂时不可用时自动回退到最近一次缓存。冷启动或缓存被清空时，会继续回退到 `fallback/` 下的最近快照。

大陆网络兼容：

- Hugging Face 和 LMSYS Arena 优先从 `hf-mirror.com` 拉取 Parquet，失败后回退 Hugging Face 官方源
- Artificial Analysis 支持 Jina 阅读器与直连两种取数方式
- 任一榜单拉取失败时，页面显示本地快照并给出提示，不会白屏
- 排行榜采用虚拟渲染：DOM 只保留视口附近约 20–30 行，滚动时按需换入，不显示列表加载动画
- 切换榜单和刷新数据时保留渐变模糊入场动画；滚动换入新行时不会重复播放加载动画

## 说明

- 页面需要通过上述本地服务访问，直接双击 HTML 无法请求接口。
- 六个胶囊图标使用各榜单官网 Logo；模型厂商图标来自 LobeHub、AIHOT、Hugging Face 官方组织头像等公开来源，豆包使用用户提供的彩色 SVG。
- 缺失品牌已尽量补齐（InclusionAI、OpenBMB、Nous Research、Thinking Machines、LG AI Research、Reflection、Xiaomi、Ant Group、Inception AI、iFlytek、TII、Arcee AI、Deep Cogito、Hugging Face、InternLM、Snowflake、Stability AI、OpenChat、DBRX 等），社区个人微调模型没有品牌 Logo 时使用首字母占位。
- 已重新检查全部品牌 Logo 的颜色：Microsoft、NVIDIA、AWS/Amazon、Tencent、StepFun、Cohere、AI21、Ai2、Xiaomi、IBM、Meta、Mistral 等均使用官方彩色版本。
- OpenAI、xAI、Nous Research、Liquid AI、Reka、KwaiKAT、Inception 等少数官方本身以单色为主的标识保留单色，并自动适配深浅模式。
- 榜单页需要网络连接才能刷新数据。


## 顶栏与设置

- 顶栏左侧为齿轮按钮，点击打开设置；右侧是刷新与深浅模式组成的胶囊
- 设置卡片从底部滑入，使用平滑缓动而非弹簧；全宽显示，顶部圆角与一级列表一致，为 24px
- 打开设置时背景只压暗、不缩放；一级界面的齿轮和胶囊按钮渐隐，避免与设置页按钮重复
- 设置卡片可按住标题区跟手下拉，松手后根据距离和速度回弹或关闭
- 设置根页不显示返回按钮，进入榜单源或新增源等三级页面后才显示返回
- 根页保留一个 iOS 风格「跟随系统」开关，切换时移动端触发震动；关闭后沿用当前主题，顶部胶囊仍可手动切换深浅
- 设置页隐藏系统滚动条，滚动时显示 3px 细指示条，停止滚动后渐隐；一级榜单列表同样适用
- 顶部齿轮和胶囊的透明度直接跟随设置卡片高度联动，不使用固定淡出动画
- 右侧胶囊整体有按压缩放，内部图标保持独立按压反馈
- 榜单源列表显示全部源，当前激活源带「当前」标记；不显示数据条数，每行只显示 logo、名称和进入箭头
- 进入三级页时二级页轻微左移，三级页从右侧覆盖进入，顶部按钮保持不动
- 三级设置页覆盖整张设置卡片，不再保留一级顶栏；顶部使用返回 + 蓝色对勾保存
- 三级榜单源页面可编辑名称和抓包网址（点击输入框唤起键盘），保存后用于本地数据抓取；不再显示刷新/状态等操作行
- 网址示例和短地址右对齐，抓包网址过长时显示省略号，点击进入编辑可查看完整内容
- 返回、关闭、确认对勾按参考图重绘：返回 28px、关闭 26px；对勾按参考图像素测量，40×40 视图、1.8px 描边、约 74° 锐角，外接框 15.6×15.5 并落在蓝色圆形的实测重心位置
- 返回箭头再左移 0.5 个视图单位，使外观几何居中
- 设置页返回/关闭/确认圆形按钮统一为 40px，与一级页齿轮使用同一个 `--control-circle` 尺寸
- 榜单源支持「新增源」，可保存自定义链接（仅本机，不参与排行榜抓取），并可在三级页面删除
- 二级设置页长按榜单源可拖动排序，使用 SortableJS 的占位与位移动画，排序结果同步到一级页胶囊顺序并持久化
- 开关按参考图复刻为 62×26 细长轨道、36×22 纯白椭圆滑块；轨道和滑块都不加描边/内描边/阴影，四周留 2px；包含 role=switch、aria-checked、弹簧与焦点环；移动端切换时触发震动（取决于浏览器支持）
- 设置内分割线两端各留 16px 内缩，不再拉满
- 设置内分组使用更大的 22px 圆角，设置卡片为全宽 24px 顶部圆角
- 设置遮罩压暗约 26%，设置卡片阴影为 `0 -4px 18px rgba(0,0,0,.07)`；深色模式使用深灰卡片配色，而不是纯黑
- 关于页只显示版本号，当前为 1.6
- 点击遮罩、关闭按钮或按 Esc 可收回设置面板，页面滚动位置保持不变

## 表格交互

- 排名列固定为 40px，数字按列居中，1–4 位数视觉重心一致；3/4 位数自动略收字号，不会和 Logo 重叠
- 长按标题行：出现一次 iOS 缩放按压态，按住不松手保持同一深度，不改变行背景和文字颜色，松手后展开
- 展开/收回使用更柔和的欠阻尼弹簧动画，约 0.45 秒；展开轻微回弹，收回会先略微压缩再弹回
- 展开后模型名支持换行，但 Logo、名称、分数的垂直相对位置与收起时一致
- 展开/收回及切换行时，长模型名会从多行平滑收回到单行省略，不会在结束瞬间闪现或跳位
- 展开的详情卡片区域不响应按压和收回，点击表格或图表不会触发缩放，也不会自动改变页面滚动位置
- 详情卡左侧对齐排名数字中线，左右留白相同；页面左右边距比原版略宽
- 折线图带纵轴刻度、单位、维度标签，纵轴按当前模型数据自动取整缩放；下方用对齐的表格列出各维度得分与模型信息
- 详情卡内不再显示「能力维度」「维度得分」「模型信息」等小标题，只保留单位说明
- 单击已展开行收回；长按另一行时，旧行收回与新行展开会同时进行，两段弹簧动画都不会丢失
- 展开高度会按实际内容测量，并同步虚拟列表的滚动高度


## 版本与发布

- 当前版本记录在 `VERSION` 文件，页面“关于”自动读取该文件
- 本项目使用 Git 管理；每次改动需要更新版本号，并重新打包本地发行版
- 更新版本并打包：

```bash
./release.sh 1.7
```

脚本会更新 `VERSION`，并把运行所需文件打包到 `dist/Synapse-1.7.zip`（`.venv`、`.cache`、`dist` 不进入仓库）。

## 第三方

- 拖拽排序：[SortableJS](https://github.com/SortableJS/Sortable) 1.15.6，MIT License，文件位于 `assets/Sortable.min.js`。
- 开关语义与部分动效参考：[ios27-design-system](https://github.com/seunghan91/ios27-design-system)，MIT License。

## GitHub Pages

仓库内已带一份可静态部署的站点：

```text
docs/
  index.html
  VERSION
  assets/
  api/rankings/*.json
```

本地生成静态站（使用 `fallback/` 快照）：

```bash
python3 scripts/build_static.py
```

### 方式一：直接从分支部署

1. 新建公开 GitHub 仓库并推送代码
2. `Settings → Pages → Build and deployment`
3. Source 选择 `Deploy from a branch`
4. Branch 选择 `main`，Folder 选择 `/docs`
5. 访问 `https://<用户名>.github.io/Synapse/`

这种方式数据是 `docs/api` 里最近一次提交的快照。

### 方式二：Actions 定时构建

`.github/workflows/pages.yml` 会在推送、手动触发和每天定时抓取后部署：

- Source 选择 `GitHub Actions`
- 首次可在 Actions 页面手动运行 `Deploy GitHub Pages`
- 数据由 Actions 现场抓取；失败时回退到 `fallback/`
- 抓包地址在线编辑在静态版只读，名称修改只保存在本机
- 定时任务可能延迟，数据不是实时

### 静态版限制

- 没有 `/api` 动态服务
- 刷新按钮只能重新读取最新部署的 JSON
- 抓包地址不能在网页里写回
- 自定义源、主题、排序仍保存在浏览器 localStorage

