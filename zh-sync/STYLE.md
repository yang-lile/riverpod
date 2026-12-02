# zh-Hans 翻译规范

英文（`website/docs`）是唯一可信的源语言。作者 Remi Rousselet 虽然是法国人，但上游一直是先写英文、
再由社区翻译，`website/docusaurus.config.js` 的 `defaultLocale` 是 `en`，`website/meta_generator.js`
也是拿各语言的 `version` 和英文比较来判断译文是否过期。法语等其他译文只是众多翻译之一，不要以它们为准。

译文路径与英文一一对应：

```
website/docs/<id>.mdx
website/i18n/zh-Hans/docusaurus-plugin-content-docs/current/<id>.mdx
```

写完后运行 `python3 zh-sync/zh_sync.py show <id>`，必须做到「段落覆盖 100%、没有结构问题」，再运行
`python3 zh-sync/zh_sync.py mark <id>` 记录同步点（同时会把 `version` 改成和英文一致）。

## 1. 文件结构

1. **frontmatter**：保留英文的全部字段；`title` 翻译成中文；`version` 与英文相同（`mark` 会自动改）。
2. **import / export / 顶层 `const`**：原样保留，但英文里的相对路径要改成从站点根开始的绝对路径，
   因为译文文件不在 `docs/` 目录下：
   - `import x from "./providers/foo";`（位于 `docs/concepts2/providers.mdx`）
     → `import x from "/docs/concepts2/providers/foo";`
   - `"!!raw-loader!./foo.dart"` → `"!!raw-loader!/docs/<目录>/foo.dart"`
   - `/src/...`、`@site/...`、`@theme/...` 不变。
3. 英文开头的 `<!-- Examples can assume: ... -->` 只给上游的 Dart 片段分析用，译文**不需要**保留。
4. **代码块**（```` ``` ````）原样复制，包括 fence 上的标记（如 ```` ```dart no-analyze ````、
   ```` ```dart name=xxx ````）。代码注释保持英文（减少以后同步的工作量）。
5. **组件**（`<Tabs>`、`<TabItem>`、`<AutoSnippet ... />`、`<Link documentID=... />`、`<Legend ... />`、
   `<CodeBlock>` 等）的标签和属性原样保留。跨多行的组件（例如 `<Legend code={...} items={[ <>文字</> ]} />`）
   里面的文字可以翻译，但模板字符串（反引号里的代码）必须原样保留。
6. **链接定义**（`[ref]: https://...`）原样保留在文末，不需要注释。

## 2. 段落：英文注释 + 中文

每一个需要翻译的块（段落、标题、列表、表格、引用、提示块里的段落）都用 `<!---`（三个短横线）注释保留
**一字不差**的英文原文（包括原来的换行），紧接着写中文：

```mdx
<!---
## What is a provider?
-->
## 什么是提供者程序？ {#what-is-a-provider}

<!---
Providers are essentially "memoized functions", with sugar on top.  
What this means is, providers are functions which will return a cached value
when called with the same parameters.
-->
提供者程序本质上是加了些语法糖的「记忆化函数（memoized function）」。  
也就是说，用相同的参数调用时，提供者程序会返回缓存的值。
```

- 英文要**整行原样复制**（不要改动行内空格、行尾的两个空格换行、`<br/>`），`zh_sync.py` 正是按行比对
  这些注释来发现上游改了哪些段落。
- `<!---` 注释的**前一行必须是空行**。紧贴在列表项或段落后面时，MDX 会把注释并入上一个块，导致编译失败。
- 一个注释可以包住多段英文（例如一整个列表），中文紧跟其后即可。
- 提示块的 `:::info` / `:::caution` 等标记行写在注释外面，类型保持不变；如果带标题（`:::tip Title`），
  标题翻译成中文。提示块内部的段落同样用注释 + 中文。
- `<TabItem>` 等组件内部的 Markdown 段落也一样用注释 + 中文。
- 多行组件（`<Legend ... />`、`<AutoSnippet ... >` 带模板字符串）内部不能放 HTML 注释，直接翻译其中的文字即可。

## 3. 标题锚点

英文和其他页面会用 `<Link documentID="..." hash="xxx" />` 或 `#xxx` 链接到某个标题，所以中文标题必须
带上英文标题生成的锚点：`## 中文标题 {#english-anchor}`。锚点规则：英文标题转小写、去掉标点和反引号、
空格换成 `-`；英文标题自带 `{#id}` 时直接用它。`zh_sync.py show` 会列出每个标题应使用的锚点。

## 4. 术语

沿用现有中文译文的用法，首次出现可以括注英文。每个译名的理由（结合函数式编程语境）见 `TERMINOLOGY.md`，修改译名时两边同步。API 名、类名、方法名一律保留英文并放在反引号里。

| 英文 | 中文 |
| --- | --- |
| provider | 提供者程序（与现有译文一致；指具体类型时写 `FutureProvider` 等原名） |
| notifier | 通知者程序 |
| consumer | 消费者（`Consumer`、`ConsumerWidget` 保留原名） |
| ref | ref / `Ref` |
| container / ProviderContainer | 容器 / `ProviderContainer` |
| scope / scoping | 作用域 |
| override | 覆盖 |
| family | family（不翻译，例如「family 提供者程序」） |
| (auto) dispose / disposal | （自动）释放 |
| invalidate | 使失效 |
| refresh | 刷新 |
| rebuild | 重建 |
| listen / watch / read | 监听 / 观察（`ref.watch`）/ 读取（`ref.read`） |
| mutation / mutate | 突变（mutation）；一般意义的 mutate 也译「突变」，不换成「修改」 |
| breaking change / change | 破坏性变更 / 变更（「变更」只用于 change） |
| offline persistence | 离线持久化 |
| retry | 重试 |
| observer | 观察者（`ProviderObserver` 保留原名） |
| code generation / codegen | 代码生成 |
| hooks | hooks（不翻译） |
| widget | widget（不翻译，现有译文混用「小部件」，新译文统一用 widget） |
| state | 状态 |
| side effect | 副作用 |
| cache | 缓存 |
| lint / riverpod_lint | lint / `riverpod_lint` |

## 5. 行文

- 意译为主，读起来像中文技术文档；不要逐词硬译。
- 中英文、中文与数字之间加空格（「使用 Riverpod 3.0」）；中文语境用全角标点。
- 保留原文的强调（`**粗体**`、`_斜体_`）和链接。
