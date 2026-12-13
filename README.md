# Synapse

AI 大模型排行榜，聚合多个公开榜单，支持搜索、排名查看、详情展开、深浅色主题和自定义源。

An AI model leaderboard that aggregates public rankings, with search, rank browsing, expandable details, light/dark themes, and custom sources.

**打开榜单 / Open:**  
https://babaite.github.io/Synapse/

**GitHub:**  
https://github.com/babaite/Synapse

---

## 功能 / Features

支持六个榜单切换、模型搜索、虚拟滚动、名次对齐、详情展开、深浅色模式、源排序和自定义源。

Switch between six leaderboards, search models, use virtual scrolling, view aligned ranks and expandable details, switch light/dark mode, reorder sources, and add custom sources.

设置页可编辑源名称、查看抓包地址；静态版中抓包地址只读，名称仅保存在本机。

In Settings, edit source names and view capture URLs. On the static site, capture URLs are read-only and names are stored locally.

---

## 数据源 / Sources

Artificial Analysis、OpenCompass、Hugging Face、LMSYS Arena、LiveBench、SuperCLUE。

Artificial Analysis, OpenCompass, Hugging Face, LMSYS Arena, LiveBench, and SuperCLUE.

GitHub Actions 每天定时抓取并生成静态 JSON，抓取失败时使用仓库内快照。

GitHub Actions fetches data daily and generates static JSON. If a fetch fails, the committed snapshot is used.

---

## 本地运行 / Run Locally

```bash
./start-server.sh
```

打开 / Open: http://127.0.0.1:8901

---

## 部署 / Deploy

GitHub Pages 托管 `docs/` 静态站，Actions 自动构建和部署。

GitHub Pages hosts the static `docs/` site; Actions builds and deploys it automatically.

Pages Source 选择 `GitHub Actions`，也可以手动部署 `main` 分支的 `/docs`。

Set Pages Source to `GitHub Actions`, or deploy the `/docs` folder from `main` manually.

---

## 版本 / Version

`1.10`

---

## 第三方 / Third-party

SortableJS (MIT)  
ios27-design-system (MIT)
