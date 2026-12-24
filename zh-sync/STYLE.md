# zh-Hans 翻译规范

英文（`website/docs`）是唯一可信的源语言。作者 Remi Rousselet 虽然是法国人，但上游一直是先写英文、
再由社区翻译，`website/docusaurus.config.js` 的 `defaultLocale` 是 `en`，`website/meta_generator.js`
也是拿各语言的 `version` 和英文比较来判断译文是否过期。法语等其他译文只是众多翻译之一，不要以它们为准。

译文路径与英文一一对应：

```
website/docs/<id>.mdx
website/i18n/zh-Hans/docusaurus-plugin-content-docs/current/<id>.mdx
```

写完后运行 `python3 zh-sync/zh_sync.py show <id>`，必须做到“段落覆盖 100%、没有结构问题”，再运行
`python3 zh-sync/zh_sync.py mark <id>` 记录同步点（同时会把 `version` 改成和英文一致）。

## 1. 文件结构

1. **frontmatter**：保留英文的全部字段；`title` 翻译成中文；`version` 与英文相同（`mark` 会自动改）。
   另有一个英文没有的 `description`（页面摘要，用于搜索结果和分享卡片），由 `mark` / `terms` 根据第一段中文自动生成，不要手改。
   不写它的话，Docusaurus 会把正文第一行 `<!---` 当成摘要。
2. **import / export / 顶层 `const`**：原样保留，但英文里的相对路径要改成从站点根开始的绝对路径，
   因为译文文件不在 `docs/` 目录下：
   - `import x from "./providers/foo";`（位于 `docs/concepts2/providers.mdx`）
     → `import x from "/docs/concepts2/providers/foo";`
   - `"!!raw-loader!./foo.dart"` → `"!!raw-loader!/docs/<目录>/foo.dart"`
   - 例外：代码片段有中文副本时，import 用指向副本的相对路径（见第 7 节，`snip` 会自动改好）。
   - `/src/...`、`@site/...`、`@theme/...` 不变。
3. 英文开头的 `<!-- Examples can assume: ... -->` 只给上游的 Dart 片段分析用，译文**不需要**保留。
4. **代码块**（```` ``` ````）复制后只翻译注释，代码和 fence 上的标记（如 ```` ```dart no-analyze ````、
   ```` ```dart name=xxx ````）保持原样。注释的规则见第 7 节。
5. **组件**（`<Tabs>`、`<TabItem>`、`<AutoSnippet ... />`、`<Link documentID=... />`、`<Legend ... />`、
   `<CodeBlock>` 等）的标签和属性原样保留。跨多行的组件（例如 `<Legend code={...} items={[ <>文字</> ]} />`）
   里面的文字可以翻译，但模板字符串（反引号里的代码）必须原样保留。
6. **链接定义**（`[ref]: https://...`）原样保留在文末，不需要注释。
7. **分割线**（单独一行的 `---`）是结构，原样保留，**不要**放进 `<!--- -->`：
   `<!---` 下一行紧跟 `---` 会被 Markdown 当成标题，页面上会露出 `<!---` 和 `-->`。`zh_sync.py` 会检查分割线数量和这种写法。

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
提供者程序本质上是加了些语法糖的“记忆化函数（memoized function）”。  
也就是说，用相同的参数调用时，提供者程序会返回缓存的值。
```

- 英文要**整行原样复制**（不要改动行内空格、行尾的两个空格换行、`<br/>`），`zh_sync.py` 正是按行比对
  这些注释来发现上游改了哪些段落。
- `<!---` 注释的**前一行必须是空行**。紧贴在列表项或段落后面时，MDX 会把注释并入上一个块，导致编译失败。
- 一个注释可以包住多段英文（例如一整个列表），中文紧跟其后即可。
- **有序列表必须用一个注释包住整个列表**，不要逐项拆成多个注释：顶格的注释会结束当前列表，后面每一项都变成
  新列表、各自从 1 开始编号（页面显示 1、1、1、1）。整段包裹后中文和英文一样全部写 `1.` 即可。
  注释也不能缩进放进列表项里：以 `1. ` 开头的英文行会被 MDX 当成嵌套列表，编译失败。
  列表项中间有代码块时，代码块之后的段落仍用缩进在该项内的注释 + 中文（见 `concepts2/containers.mdx`）。
- 提示块的 `:::info` / `:::caution` 等标记行写在注释外面，类型保持不变；如果带标题（`:::tip Title`），
  标题翻译成中文。提示块内部的段落同样用注释 + 中文。
- `<TabItem>` 等组件内部的 Markdown 段落也一样用注释 + 中文。
- 多行组件（`<Legend ... />`、`<AutoSnippet ... >` 带模板字符串）内部不能放 HTML 注释，直接翻译其中的文字即可。

## 3. 标题锚点

英文和其他页面会用 `<Link documentID="..." hash="xxx" />` 或 `#xxx` 链接到某个标题，所以中文标题必须
带上英文标题生成的锚点：`## 中文标题 {#english-anchor}`。锚点规则：英文标题转小写、去掉标点和反引号、
空格换成 `-`；英文标题自带 `{#id}` 时直接用它。`zh_sync.py show` 会列出每个标题应使用的锚点。

## 4. 术语

沿用现有中文译文的用法，首次出现可以括注英文。每个译名的理由（结合函数式编程语境）见 `website/i18n/zh-Hans/TERMINOLOGY.md`（面向读者，随中文翻译一起提交上游），修改译名时两边同步。API 名、类名、方法名一律保留英文并放在反引号里。

| 英文 | 中文 |
| --- | --- |
| provider | 提供者程序（与现有译文一致；指具体类型时写 `FutureProvider` 等原名） |
| notifier | 通知者程序（正文统一用中文，不要和 “Notifier” 混用；指类时写 `Notifier`） |
| notifier provider | 基于通知者程序的提供者程序（上下文清楚时可简称“这类提供者程序”；类名写 `NotifierProvider`） |
| listener / listen | 监听器 / 监听 |
| expose | 对外提供（“expose a value” → “对外提供一个值”），不要译成“暴露” |
| reactive / reactivity | 响应式 / 响应式更新 |
| annotation | 注解（`@riverpod`），不要和 comment（注释）混淆 |
| boilerplate | 样板代码 |
| modifier（`.family`、`.autoDispose`） | 修饰符 |
| consumer | 消费者（`Consumer`、`ConsumerWidget` 保留原名） |
| ref | ref / `Ref` |
| container / ProviderContainer | 容器 / `ProviderContainer` |
| scope / scoping | 作用域 |
| override | 覆盖 |
| family | family（不翻译，例如“family 提供者程序”） |
| (auto) dispose / disposal | （自动）释放 |
| invalidate | 使失效 |
| refresh | 刷新 |
| rebuild | 重建 |
| listen / watch / read | 监听 / 观察（`ref.watch`）/ 读取（`ref.read`） |
| mutation / mutate | 突变（mutation）；一般意义的 mutate 也译“突变”，不换成“修改” |
| mutable / immutable | 可变 / 不可变（例外：描述性质，不译“突变”） |
| breaking change / change | 破坏性变更 / 变更（“变更”只用于 change） |
| offline persistence | 离线持久化 |
| retry | 重试 |
| observer | 观察者（`ProviderObserver` 保留原名） |
| code generation / codegen | 代码生成 |
| hooks | hooks（不翻译） |
| widget | widget（不翻译，现有译文混用“小部件”，新译文统一用 widget） |
| state | 状态 |
| side effect | 副作用 |
| cache | 缓存 |
| lint / riverpod_lint | lint / `riverpod_lint` |

## 5. 行文与标点

- 意译为主，读起来像中文技术文档；不要逐词硬译。
- 中英文、中文与数字之间加空格（“使用 Riverpod 3.0”）。
- 中文语境一律用全角标点：，。、；：？！（）——……
  - 引号用简体中文弯引号：双引号 “”，嵌套时用单引号 ‘’；**不用**直角引号「」『』，也不用半角 `"` `'`。
  - 括号里即使是英文也用全角括号：“突变（mutation）”。
  - 省略号用 `……`，破折号用 `——`，不要用 `...` 和 ` - `。
- 以下情况保留半角符号：代码与行内代码、JSX 属性（`label: "..."`、`alt="..."`）、原样引用的英文报错信息、链接地址。
- 保留原文的强调（`**粗体**`、`_斜体_`）和链接。

## 6. 术语角标

`TERMINOLOGY.md` 里有专门说明的术语（提供者程序、通知者程序、释放、突变），在**每篇译文里第一次出现**时加一个上标“注”，
链接到术语对照中对应的小节：

```mdx
突变（mutation）<sup><a href="https://github.com/rrousselGit/riverpod/blob/master/website/i18n/zh-Hans/TERMINOLOGY.md#mutation--突变" title="译名说明：mutation">注</a></sup>目前处于实验阶段……
```

角标不用手写：`python3 zh-sync/zh_sync.py terms` 会先删除全部旧角标，再在每个术语第一次出现在正文的位置重新加上
（跳过标题、代码、链接文字和组件；紧跟的英文括注会和术语放在一起）；`mark` 时也会自动运行。
要增减术语，修改 `zh_sync.py` 里的 `TERMS`。

链接写 fork 的地址，`upstream_pr.sh` 生成上游分支时会自动换成 `rrousselGit/riverpod` 的地址。
术语对照只能链接到 GitHub：Docusaurus 只为英文里存在的文档生成页面，只放在 zh-Hans 目录里的页面不会出现在网站上。

## 7. 代码注释

代码里的英文注释也要翻译，包括 mdx 代码块里的注释和 import 进来的代码片段里的注释。**代码本身一个字符都不能改。**

- 注释符号和缩进保留（`//`、`///`、`/* */`、行尾注释），多行注释可以按中文重新断行。
- 原样保留：`// {@template x}`、`// {@endtemplate}`、`/* SNIPPET START */`、`/* SNIPPET END */`、`// ignore: ...`、
  `// ignore_for_file: ...`、`// dart format off/on`、`// highlight-next-line` / `highlight-start` / `highlight-end`（Docusaurus 代码高亮标记）；注释掉的代码；注释里的 API 名和引号中的程序输出。
- **import 进来的片段**：英文片段在 `website/docs/` 下，不能直接改。运行 `python3 zh-sync/zh_sync.py snip <id>`，
  它会把含英文注释的片段（只看 `/* SNIPPET START */` 到 `/* SNIPPET END */` 之间实际显示的部分）复制到译文目录下的对应位置，
  并把译文的 import 改成指向副本的相对路径，然后翻译副本里的注释即可。已有的副本不会被覆盖。
- 为什么不用上游的 `{@template}` + `translations={{...}}` 机制：只有约一半的英文注释包了 `{@template}`，
  用它就得去改上游的英文片段，违背“只提交翻译”的原则；副本方式完全落在 `website/i18n/zh-Hans` 里。
- `zh_sync.py` 会检查：
  - 代码块和副本里是否还有英文注释（英文说明性文字；注释掉的代码、单个标识符、链接不算。`// optional: state = ...;` 这类“说明词: 代码”的注释算说明，要把前面的说明词译出来，如 `// 可选：state = ...;`）；
  - 副本去掉注释后是否与英文片段逐行一致；英文改了代码，副本也要同步改；
  - 引用的英文片段有英文注释、却没有建立副本；
  - 文档的英文版本包括它 import 的所有片段，片段有提交时文档会变成“待确认”，`diff <id>` 也会显示片段的改动。
- 确实应该保留英文的注释（例如示例数据），把它加进 `state.json` 的 `code_comment_keep_english` 列表。

## 8. 行文要求（来自 2026-12 的全文审阅）

审阅发现的问题大多不是单个词，而是整句照搬英文结构。翻译时注意：

- **人称统一用“你”**，不用“您”；能省略的“你的”“我们的”就省略（“你的提供者程序” → “提供者程序”）。
- **按中文语序重组句子**，不要逐词对应：
  - until / once / by doing / in order to 这类结构，先说条件再说结果：
    “The provider is disposed until no longer listened” → “提供者程序不再被监听后，就会被释放”。
  - 长定语拆开：“一个在被监听时会自动重新计算其状态的提供者程序” → “这个提供者程序被监听时，会自动重新计算状态”。
  - 被动句改主动句：“状态会被它读取” → “它会读取状态”。
- **指代要清楚**：英文的 it / they / its 在中文里常常指代不明，必要时直接重复名词，不要满篇“其”“它们”。
- **避免机翻腔**：“实用程序”（utilities → 工具方法）、“潜在地”、“派生程序”、“使用者程序”、“样板文件”、“处理掉”等。
- **逻辑关系不要译丢或译反**：because / so / however / while / unless 等连接词要和原文一致，while 有时是“虽然”，有时是“与此同时”。
- **表格、组件里的文字（TabItem 标签、Legend 说明）也要翻译**，标签名是代码时除外。单行组件标签之间的文字（如 `<td>Before</td>` → `<td>迁移前</td>`）可以翻译，组件的 `label` / `title` 属性同理（如 TabItem 的 `label="Modifiable (notifier)"`），类名、包名除外。`zh_sync.py` 只比对标签和其余属性的结构。
- 代码注释里的标识符用反引号（组件内联代码 `raw={`...`}` 里除外，那里不能用反引号）。
