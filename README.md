# 公务员行测真题 · 命令行刷题

基于 [ERRRC/xingcezhenti](https://github.com/ERRRC/xingcezhenti) 真题库（2016–2026，515 套卷 / 58,890 题）的本地纯文本刷题工具。

## 快速开始

```bash
# 换机部署
git clone git@github.com:zxc67373/civil-service-examination.git
cd civil-service-examination
gunzip -c bank/tiku.db.gz > bank/tiku.db   # 解压题库

# 任意目录启动（已装 /usr/local/bin/civil-exam）
civil-exam
civil-exam --module 数量关系 --year 2024 --random 20
civil-exam --list
```

## 核心设计：纯文本，零图片渲染

终端无法清晰显示图片，因此：

| 类型 | 处理 |
|---|---|
| **公式图**（3.3 万张） | OCR 转文本内联：`3.4%`、`=现期量/(1+r)`。**质量门过滤乱码**，不可信的显示 `〔式〕` |
| **题图**（图表/照片） | 显示 `〔图〕` 占位；依赖图形的题默认不进入题库 |

**默认只刷「信息完整」题**（题干/选项无图形依赖）：**53,525 道（91%）**。
菜单 `7` 可切换「全部题」（含 `〔图〕/〔式〕` 占位的题）。

## 交互菜单

```
1. 按模块 + 年份刷真题
2. 按模块随机刷题
3. 全库随机刷题
4. 指定试卷逐题刷
5. 错题重练（本会话）
6. 题库统计
7. 切换题目范围（仅完整题 / 全部题）
```

答题：`A`…`H` 作答 · `?` 看答案解析 · `s` 跳过 · `q` 结束

## 各模块可完整作答比例

| 模块 | 完整/总数 |
|---|---|
| 言语理解与表达 | 15,980/16,000 (100%) |
| 政治理论 | 2,303/2,305 (100%) |
| 常识判断 | 8,839/9,163 (96%) |
| 资料分析 | 7,721/8,115 (95%) |
| 数量关系 | 5,548/6,448 (86%) |
| 判断推理 | 13,134/16,859 (78%) |

> 判断推理的图形推理题（约 3,700 题）在终端无法完整呈现，默认排除。

## 文件结构

```
civil-service-examination/
├── tiku.py              # 刷题 CLI 主程序
├── parse_bank.py        # md → 结构化题库 SQLite
├── fix_bank.py          # 判断题选项/答案恢复/图片标记
├── ocr_formulas.py      # 公式图 OCR（tesseract）
├── download_images.py   # 图片下载（换机可选）
├── bank/
│   ├── tiku.db          # 题库（本地，gitignore）
│   ├── tiku.db.gz       # 压缩题库（入库 32MB）
│   └── formula_text.json # 公式 OCR 文本映射
└── xingcezhenti/        # 源仓库（md + 图片，gitignore）
```

## 重建题库

```bash
python3 parse_bank.py    # 源 md → tiku.db
python3 fix_bank.py      # 修复选项/答案 + 图片标记
python3 ocr_formulas.py  # 公式 OCR（可选，需 tesseract）
gzip -9 -c bank/tiku.db > bank/tiku.db.gz
```

## 数据修复记录

- 判断题（正确/错误）补 A/B 选项：107 题
- 从解析恢复缺失答案：4 题
- 无缺答案、无空选项
- 公式手工校对高频错误：约 160 条
