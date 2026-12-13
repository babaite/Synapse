# Synapse

中文：AI 大模型排行榜，聚合多个公开榜单，支持搜索、排名对比、详情展开、深浅色主题和自定义源。

English: An AI model leaderboard that aggregates public rankings, with search, rank comparison, expandable details, light/dark themes, and custom sources.

**打开榜单 / Open the leaderboard:**  
https://babaite.github.io/Synapse/

**GitHub 仓库 / Repository:**  
https://github.com/babaite/Synapse

---

## 功能 / Features

中文：支持六个榜单切换、模型搜索、虚拟滚动、名次对齐、展开详情、深浅色模式、源排序和自定义源。

English: Switch between six leaderboards, search models, virtual scrolling, aligned ranks, expandable details, light/dark mode, source reordering, and custom sources.

中文：设置页可编辑源名称、查看抓包地址；静态版中抓包地址只读，名称仅保存在本机。

English: In Settings you can edit source names and view capture URLs. On the static site, capture URLs are read-only and names are stored locally.

---

## 数据源 / Sources

中文：Artificial Analysis、OpenCompass、Hugging Face、LMSYS Arena、LiveBench、SuperCLUE。

English: Artificial Analysis, OpenCompass, Hugging Face, LMSYS Arena, LiveBench, and SuperCLUE.

中文：GitHub Actions 每天定时抓取并生成静态 JSON，抓取失败时使用仓库内快照。

English: GitHub Actions fetches data daily and generates static JSON. If a fetch fails, the committed snapshot is used.

---

## 本地运行 / Run Locally

中文：启动本地 Python 服务。

English: Start the local Python server.

```bash
./start-server.sh
```

打开 / Open: http://127.0.0.1:8901

---

## 部署 / Deploy

中文：GitHub Pages 托管 `docs/` 静态站，Actions 自动构建和部署。

English: GitHub Pages hosts the static `docs/` site; Actions builds and deploys it automatically.

中文：Pages Source 选择 `GitHub Actions`。也可以手动部署 `main` 分支的 `/docs`。

English: Set Pages Source to `GitHub Actions`, or deploy the `/docs` folder from `main` manually.

---

## 版本 / Version

中文：当前版本 `1.7`。

English: Current version `1.7`.

---

## 第三方 / Third-party

SortableJS (MIT)  
ios27-design-system (MIT)
