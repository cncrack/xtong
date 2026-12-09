"""第二平台控制台的页面（单页，原生 JS + fetch 轮询，不引前端框架）。

刻意做成一个字符串常量：面板要能塞进单文件 exe，多一个静态目录就多一处打包路径
要维护。轮询 4 秒——比自己写 WebSocket 稳，面板崩了页面也还能显示最后一次数据。
"""

PAGE = r"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>第二平台控制台</title>
<style>
:root{--bg:#f5f6f8;--card:#fff;--line:#e3e6eb;--txt:#1f2328;--dim:#6b7280;
      --ok:#12805c;--warn:#a86200;--bad:#b42318;--accent:#1f6feb;
      --shadow:0 1px 2px rgba(16,24,40,.04),0 1px 3px rgba(16,24,40,.06)}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--txt);
     font:15px/1.6 -apple-system,"Segoe UI","Microsoft YaHei",sans-serif}
header{display:flex;align-items:center;gap:12px;padding:12px 20px;background:var(--card);
       border-bottom:1px solid var(--line);position:sticky;top:0;z-index:9;
       box-shadow:0 1px 3px rgba(16,24,40,.05)}
h1{font-size:18px;margin:0;font-weight:700;letter-spacing:.01em}
/* 账号切换器（2026-11-02）：头部原来的 <select> 账号一多就长得没法用，
   改成「当前账号按钮 + 可搜索弹层」，列表限高滚动。 */
.asw{position:relative;flex:0 0 auto}
.asw-btn{display:flex;align-items:center;gap:7px;max-width:220px;
         border:1px solid var(--line);border-radius:7px;background:#fff;
         padding:5px 10px;font:inherit;font-size:13.5px;cursor:pointer}
.asw-btn:hover{border-color:var(--accent);color:var(--accent);background:#f5f9ff}
.asw-btn #asw-name{overflow:hidden;text-overflow:ellipsis;white-space:nowrap;
                   min-width:0;font-weight:600}
.asw-caret{color:var(--dim);font-size:11px;flex:0 0 auto}
/* 弹层用 fixed 定位（坐标由 JS 按按钮位置算），层级要压过 header 与页面内容 */
.asw-pop{position:fixed;z-index:120;width:250px;max-width:calc(100vw - 20px);
         background:var(--card);border:1px solid var(--line);border-radius:10px;
         box-shadow:0 10px 30px rgba(16,24,40,.22);padding:8px}
.asw-pop[hidden]{display:none}
.asw-pop input{width:100%;box-sizing:border-box;font:inherit;font-size:13px;
               border:1px solid var(--line);border-radius:6px;padding:6px 9px;
               margin-bottom:6px}
.asw-list{max-height:320px;overflow:auto}
.asw-item{display:flex;align-items:center;gap:8px;width:100%;border:0;
          border-radius:6px;background:none;padding:7px 9px;cursor:pointer;
          text-align:left;font:inherit;font-size:13.5px}
.asw-item:hover{background:#f0f6ff}
.asw-item.cur{background:#eaf2ff;font-weight:700;color:var(--accent)}
.asw-item .asw-name{flex:1 1 auto;min-width:0;overflow:hidden;
                    text-overflow:ellipsis;white-space:nowrap}
.asw-item .asw-label{flex:0 0 auto;color:var(--dim);font-size:11.5px}
.asw-empty{color:var(--dim);font-size:12.5px;padding:8px 9px}
@media (max-width:760px){
  .asw-btn{max-width:140px}
  .asw-pop{left:8px;right:8px;width:auto!important}
}
h2{font-size:15px;margin:0 0 12px;color:var(--txt);font-weight:700;letter-spacing:.02em;
   display:flex;align-items:center;gap:8px;flex-wrap:wrap}
h2::before{content:"";width:4px;height:15px;border-radius:2px;background:var(--accent);
           flex:0 0 auto}
/* 12 栏网格：宽屏下「账号与任务」+「浏览器与会话」两张短信息卡各占 6 栏并排；
   节进度/作答/记录三张表一律独占整行（并排会把「详情」列挤到 45px 折行）。
   窄屏（<1000px）自动堆叠成单列。 */
main{max-width:1280px;margin:0 auto;padding:16px 18px 60px;
     display:grid;grid-template-columns:repeat(12,minmax(0,1fr));gap:14px;align-items:start}
section{grid-column:span 12;background:var(--card);border:1px solid var(--line);
        border-radius:12px;padding:16px 20px;box-shadow:var(--shadow)}
/* 宽屏：账号表格需要宽度（9 列约 940px），所以**整行独占**；
   浏览器卡是短信息，跟在全宽表格下面当一条状态带。
   （原来的 6+6 并排在换成表格后不再合适：表格挤到 600px 会折行。） */
@media (min-width:1000px){
  /* 账号视图内部：左表格 9 栏 + 右浏览器 3 栏，**两栏等高**。
     ⚠ 2026-11-02 修重叠：这里必须用**固定 height**，不能只给 max-height。
     原因：内部 #accounts / #acct-side 用的是 flex:1 1 auto，flex 需要一个确定的
     容器高度才能算出"剩余空间"；只给 max-height 时基准是内容高度，
     内容一多就把容器撑开、溢出压到下面的节进度上（用户："重叠在一起了"）。
     height:62vh 是确定的，内部超出部分各自 overflow:auto 在栏内滚动。 */
  #view-accounts .split{display:grid;grid-template-columns:minmax(0,8fr) minmax(0,4fr);
                        gap:14px;align-items:stretch;
                        flex:0 0 auto;height:82vh;min-height:500px;max-height:1000px}
  .split-main,.split-side{display:flex;flex-direction:column;min-width:0;min-height:0;
                          background:var(--card);border:1px solid var(--line);
                          border-radius:12px;padding:16px 18px;box-shadow:var(--shadow);
                          overflow:hidden}
  .split-main>#accounts{overflow:auto;flex:1 1 auto;min-height:0}
  /* 右栏两段（用户 2026-11-02：「右栏底部没看到账号详情，要注意要对齐」）：
     原来 #browser 是 flex:0 0 auto（按内容撑高），内容一多就把 62vh 占满，
     下面的 #acct-side 只拿到几十像素甚至 0 → 看不见。
     现在：上半段（浏览器信息）限高并在内部滚动，下半段（账号详情）保底 180px。 */
  /* 右栏现在是 4fr（更宽），浏览器区能显示更完整的内容（用户：
     「右侧栏宽度要调大些，不然浏览器与会话中有些下面内容看不全」）。
     2026-11-06 返工：原来 max-height:52%，加上按钮占了几行高之后，
       **Chrome / profile 路径被挤进内部滚动区、肉眼看不见**（用户反馈「路径都没有了」）。
       现在提到 68%，并把按钮组设为 `flex:0 0 auto`（不参与挤压），
       确保路径那几行始终在可视范围内。 */
  .split-side>#browser{flex:0 1 auto;overflow:auto;min-height:0;max-height:68%}
  .split-side>#acct-side{flex:1 1 auto;overflow:auto;min-height:150px;
                         margin-top:10px;padding-top:10px;
                         border-top:1px solid var(--line)}
  /* 表格自己不要再套一层滚动：外层 #accounts 已经在滚了，
     两层 max-height 叠起来会让高度计算失真（这是重叠的诱因之一）。 */
  /* 表头吸顶（用户 2026-11-02：「列标题要固定在最上面，像表格冻结一样」）：
   .table-wrap 必须 overflow:visible —— 否则它自己成了滚动容器（又从不滚动），
   thead 的 sticky 就永远不生效。让 #accounts 当唯一的滚动容器。 */
  .split-main>#accounts .table-wrap{overflow:visible;max-height:none;
                                    border:0;border-radius:0}
  /* 节进度的待学/已完成：**上下排列，不并排**（2026-12-09 用户要求重新布局）。
     ⚠ 原来这里是 `1fr 1fr`（两列并排），每区只有约 550px —— 5 列塞不下，
     于是反复出现「已完成」列表的水平滚动条，我前后改了 3 次（min-width、
     padding、标签缩短）都是治标。**宽度不够是根本原因**，改单列后每区约
     1100px，横滑条从根上消失。
     纵向变长用 `.table-wrap{max-height:min(52vh,420px)}` + 内部滚动兜住。 */
  #sec-sections .sec-cols{display:grid;grid-template-columns:1fr;gap:12px;
                          align-items:start}
}
@media (max-width:999px){
  #view-accounts .split{display:flex;flex-direction:column;gap:14px}
  .split-main,.split-side{background:var(--card);border:1px solid var(--line);
                          border-radius:12px;padding:16px 18px}
  #sec-sections .sec-cols{display:grid;grid-template-columns:1fr;gap:12px}
}
/* ================================================================ 移动端适配
   约定：**任何界面改动都要在 375px 宽下可用**（见 AGENTS.md「移动端可用」）。
   断点：760px 以下按手机处理；1000px 以上才启用左右分栏。 */
@media (max-width:760px){
  body{font-size:14px}
  main{padding:10px 10px 40px;gap:10px}
  header{padding:8px 10px;gap:8px;flex-wrap:wrap}
  h1{font-size:16px}
  h2{font-size:14px}
  section{padding:12px;border-radius:10px}
  /* 窄屏节列表也保持滚动条，只是高度与最小宽收窄（仍够横滑看全关键列） */
  details.blk>.body .table-wrap{max-height:50vh}
  details.blk>.body .table-wrap table{min-width:440px}
  /* ⚠ 2026-12-09 教训：这里曾经加过一个 `@media (min-width:761px)` 块想
     覆盖 `min-width:520px`，**但覆盖失败了** —— 那条 520px 写在主样式里
     （文件更靠后的 L684），同优先级后者优先，反向覆盖被它吃掉。
     所以修复改到主样式那条本身（见 L684 附近注释），这里不再重复定义。

     窄屏节表格的保底宽度由上面 L131 的 `min-width:440px` 负责；
     宽屏走主样式的 `min-width:0;width:100%` 自适应。
     节名第一列的 180px 保底在主样式里已有（td:nth-child(1)），无需重复。 */
  /* TAB 条：可横向滑动，不换行 */
  .pagetabs{width:100%;overflow-x:auto;-webkit-overflow-scrolling:touch}
  .pagetabs button{padding:7px 14px;font-size:13px}
  /* 账号视图：取消固定高度，右栏堆到下方 */
  #view-accounts .split{display:flex;flex-direction:column;height:auto;
                        min-height:0;max-height:none;gap:10px}
  .split-main,.split-side{overflow:visible;padding:12px}
  .split-main>#accounts{max-height:62vh}
  /* 账号表：允许横滑，列不被压扁（9 列塞进 375px 必然要滑） */
  table.acct-tbl{min-width:680px}
  table.acct-tbl th,table.acct-tbl td{padding:5px 6px}
  /* 右栏里浏览器信息与详情不再限制高度 */
  .split-side>#browser,.split-side>#acct-side{max-height:none;min-height:0;flex:0 0 auto}
  /* 工具条：搜索独占一行，其余换行 */
  .acct-tools{flex-wrap:wrap;gap:6px}
  .acct-tools input[type=search]{flex:1 1 100%;min-width:0}
  .acct-tools select{flex:1 1 auto;min-width:0}
  .chips{flex-wrap:wrap}
  /* 批量条：允许换行（手机上按钮多） */
  .acct-batch{flex-wrap:wrap}
  /* 表单与 AI：全部单列 */
  .form-cols{grid-template-columns:1fr}
  .ai-wrap{grid-template-columns:1fr}
  .sec-cols{grid-template-columns:1fr}
  /* 按钮放大到手指可点 */
  button{padding:8px 12px}
  button.mini{padding:6px 10px;font-size:13px}
  .acct-batch button{font-size:13px}
  /* 表格类区块可横滑 */
  #sec-sections,#sec-work,#sec-ops{overflow-x:auto}
  #sec-sections .table-wrap,#sec-work .table-wrap,#sec-ops .table-wrap{max-height:none}
}
/* 超窄屏（旧手机/分屏）：再收一档 */
@media (max-width:420px){
  main{padding:8px 8px 32px}
  section{padding:10px}
  .pagetabs button{padding:6px 10px;font-size:12.5px}
  h1{font-size:15px}
}

/* ---------------------------------------------------------------- 整页级 TAB
   用户 2026-11-02：「账号设置与AI模型这两个标签页是要占整个区域的，不是只显示账号与任务
   列表区域的」「页面的设计太低级感了」。所以：
   - TAB 条横跨整宽、做成**分段控件**（segmented control），不是细下划线
   - 每个视图独占整行（.pageview 默认 grid-column:span 12）
   - 选中态用实心白底 + 阴影，未选中是透明，视觉层次清楚 */
.pagetabs{grid-column:span 12;display:flex;gap:4px;padding:4px;
          background:#eceef2;border-radius:10px;width:fit-content;max-width:100%;
          box-shadow:inset 0 1px 2px rgba(16,24,40,.06)}
.pagetabs button{border:0;border-radius:7px;background:none;padding:8px 22px;
                 color:var(--dim);font-size:14px;font-weight:600;cursor:pointer;
                 transition:background .15s,color .15s,box-shadow .15s;
                 white-space:nowrap}
.pagetabs button:hover{color:var(--accent);background:rgba(255,255,255,.6)}
.pagetabs button.on{background:var(--card);color:var(--accent);
                    box-shadow:0 1px 3px rgba(16,24,40,.12)}
.pageview{display:none;grid-column:span 12}
.pageview.on{display:block}
/* bare = 这个视图自己不要卡片外观：它内部已经是多张卡（.split-main/.split-side
   以及节进度/本次作答/操作记录），再套一层卡片就是"卡套卡"。
   ⚠ 2026-11-02 修 bug：这里**绝不能**无条件写 display:flex ——
   `.pageview.bare`（两个类）比 `.pageview`（一个类）更具体，
   会把 `.pageview{display:none}` 顶掉 → 账号视图永远显示、盖住另外两个页签，
   表现就是"点页签没反应"。display 只在 .on 时才设。 */
.pageview.bare{background:none;border:0;border-radius:0;padding:0;box-shadow:none}
.pageview.bare.on{display:flex;flex-direction:column;gap:14px}
/* 视图内部的后续区块（节进度/本次作答/操作记录）各自是卡片 */
.pageview.bare>section{margin:0}
/* 账号视图内的两栏由 .split 承担；这两个类只在视图里用 */
.split-main>#accounts{min-height:0}
.view-head{display:flex;align-items:center;justify-content:space-between;
           gap:10px;flex-wrap:wrap;margin:0 0 10px}
.view-head h2{margin:0}
/* 表单两列：左列基本信息、右列额度与凭据，窄屏自动单列 */
/* 账号设置：三列卡片分组（2026-11-02 重做）。原来是一个两列表单、用虚线标题分隔，
   字段一多就分不清组；现在每组一张浅底卡片，标题带下边框。 */
.form-cols{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));
           gap:14px;align-items:start}
@media (max-width:1100px){.form-cols{grid-template-columns:1fr 1fr}}
@media (max-width:760px){.form-cols{grid-template-columns:1fr}}
/* ⚠ 必须写 grid-column:auto —— 基础规则里有 section{grid-column:span 12}，
   而 .fcard 是 <section>；不覆盖就会每张卡占满整行 → 三栏退化成上下堆叠。
   这就是「看不到 3 栏效果」的原因。阴影也要清掉（section 自带）。 */
.fcard{grid-column:auto;margin:0;padding:12px 14px;background:#fafbfc;
       border:1px solid var(--line);border-radius:10px;box-shadow:none}rder-radius:10px;box-shadow:none}
.fcard h3{font-size:12.5px;font-weight:700;color:var(--txt);margin:0 0 10px;
          padding-bottom:7px;border-bottom:1px solid var(--line);
          letter-spacing:.04em}
.fcard .fld{grid-template-columns:78px 1fr;gap:3px 8px;margin-bottom:7px;font-size:13px}
/* 说明压到 11.5px / 行高 1.3：7 条说明是卡片偏高的主因（用户："信息长了"） */
.fcard .fld .hint{grid-column:2;font-size:11.5px;line-height:1.3}
.fcard input[type=text],.fcard input[type=number],.fcard input[type=password]{
  padding:5px 8px;font-size:13px}
.fcard .row{gap:5px}
.form-grid{display:grid;grid-template-columns:1fr 1fr;gap:0 26px;align-items:start}
@media (max-width:860px){.form-grid{grid-template-columns:1fr}}
.form-grid .fld{grid-template-columns:110px 1fr}
.form-grid .fld .hint{grid-column:2}
.form-sec{grid-column:1/-1;margin:6px 0 4px;padding-top:10px;border-top:1px dashed var(--line);
          color:var(--dim);font-size:12.5px;font-weight:700;letter-spacing:.04em}
.form-sec:first-child{margin-top:0;padding-top:0;border-top:0}
/* 搜索命中高亮：命中片段黄底加粗，扫一眼就知道为什么这行被筛出来 */
mark.hit{background:#fff3bf;color:inherit;padding:0 1px;border-radius:2px;
         font-weight:700;box-shadow:inset 0 -1px 0 #f0c000}
/* 表单底部动作条：贴在卡片内，不再用弹窗 */
.form-actions{display:flex;gap:8px;justify-content:flex-end;align-items:center;
              margin-top:16px;padding-top:14px;border-top:1px solid var(--line)}
.form-actions .sp{flex:1}
/* 账号表格（替代原卡片视图）：见下方 .acct-tbl 一组规则。
   卡片每张 ~222px 高、20 个账号要 2300px；表格每行 ~44px、20 个约 1040px 且能在固定区滚动。 */
/* ---------------------------------------------------------------- 账号表格
   为什么从卡片改成表格（用户 2026-10-30 提议）：卡片每张 ~222px 高，6 个账号 ~700px、
   20 个账号 ~2300px；表格每行 ~44px，6 个 ~310px、20 个 ~1040px（固定区内滚动）。
   同样空间能多放 2~3 倍账号，而且**列对齐才能横向比较**（谁的额度用完了、谁端口没开）。 */
/* 筛选工具条（用户 2026-11-02 两次要求）：
   ① 「是否可安排在一行显示」→ 正常宽度下排一行
   ② 「右边都出现滚动条」→ **不能用 overflow-x:auto**
   所以：尺寸整体收紧（搜索框 120px、下拉 12.5px 字号、快捷按钮 12px），
   并留 flex-wrap:wrap 兜底 —— 窗口特别窄时换行，而不是出滚动条。 */
.acct-tools{display:flex;gap:5px;align-items:center;flex-wrap:wrap;
            margin:0 0 8px}
.acct-tools input[type=search]{font:inherit;font-size:13px;flex:0 1 120px;
  min-width:96px;border:1px solid var(--line);border-radius:6px;padding:5px 8px}
.acct-tools select{font:inherit;border:1px solid var(--line);border-radius:6px;
  background:#fff;padding:4px 5px;cursor:pointer;flex:0 0 auto;font-size:12.5px}
.chips{display:flex;gap:3px;flex-wrap:nowrap;flex:0 0 auto}
.chips button{padding:3px 7px;font-size:12px;white-space:nowrap}
/* 统计 + 批量操作**同一行**（用户 2026-11-02 要求），
   同样不能出横向滚动条（用户截图反馈），所以去掉 overflow-x 并收紧按钮。 */
.acct-batch{display:flex;gap:5px;align-items:center;flex-wrap:wrap;
            min-height:0;margin:0 0 8px}
.acct-batch:not(:empty){padding:6px 9px;background:#f7f9fc;border:1px solid var(--line);
                        border-radius:8px}
.acct-batch .tag{flex:0 0 auto;font-size:12px;padding:1px 7px}
.acct-batch button{flex:0 0 auto;white-space:nowrap;padding:3px 9px;font-size:12.5px}
.acct-batch b{font-size:12.5px;white-space:nowrap}
/* 统计与批量操作之间的竖分隔线 */
.bb-sep{flex:0 0 auto;width:1px;height:16px;background:var(--line);margin:0 3px}
/* 按钮里的补充说明（如「开始学习（跳过 2 个在跑）」）：比按钮字小一号且不抢色，
   窄屏也保持单行不撑破（2026-11-06 用户问「运行中为何还能勾选」时加） */
.bb-note{font-size:11px;opacity:.75;margin-left:2px}
/* 列宽策略（2026-11-02 修）：
   原来 table-layout:auto，没设 width 的「账号」列会吸走全部余量 →
   名字靠左、右边留一大片空白。改成 fixed + 百分比，余量按比例分给各列。 */
table.acct-tbl{table-layout:fixed}
table.acct-tbl th,table.acct-tbl td{overflow:hidden;text-overflow:ellipsis}
/* ⚠ **复选框列不能有 ellipsis**（2026-11-07 用户两次圈出的"小点"就是它）：
   第一列声明 28px，但 `td padding:6px 8px` 吃掉 16px → 内容区只剩 ~19.5px，
   而 Chrome 默认复选框 ~13px + `text-align:center` 的余量 →
   溢出的部分被 `text-overflow:ellipsis` 渲染成「…」，在 7px 宽的空间里就
   看起来是**一个孤立的小圆点**（放大 4 倍截图确认过）。
   这里单独放开：不裁剪、不加省略号，并把列宽补到能真装下复选框。 */
table.acct-tbl th.c-pick,table.acct-tbl td.c-pick{
  overflow:visible;text-overflow:clip;white-space:nowrap;padding:6px 4px}
table.acct-tbl th.c-pick{width:34px}
table.acct-tbl td.c-pick input{margin:0;vertical-align:middle}
/* 表头居中（用户 2026-11-02 要求） */
table.acct-tbl thead th{text-align:center}
table.acct-tbl thead th.num{text-align:center}
table.acct-tbl{font-size:13.5px}
table.acct-tbl th{font-size:12.5px;padding:6px 8px}
table.acct-tbl td{padding:6px 8px;vertical-align:middle}
table.acct-tbl tbody tr{cursor:pointer}
table.acct-tbl tbody tr.cur{background:#f0f6ff;
  box-shadow:inset 3px 0 0 var(--accent)}
table.acct-tbl tbody tr.off{opacity:.55}
table.acct-tbl td.c-name b{font-size:14.5px}
table.acct-tbl td.c-today b{font-size:15px;color:var(--accent);
  font-variant-numeric:tabular-nums}
/* 操作列：图标按钮组，单行不折行（折行会让行高翻倍）。
   9 栏下操作列约 200px，4 个图标 + 间距 ≈ 150px，放得下；
   若将来加按钮，优先缩图标间距而不是允许折行。 */
/* 操作列不裁剪：按钮被 ellipsis 截掉会露出半个、且悬停会误激活（用户 2026-11-02） */
table.acct-tbl td.c-ops{white-space:nowrap;text-align:right;overflow:visible}
table.acct-tbl th.c-ops{overflow:visible}
table.acct-tbl td.c-ops button{margin-left:3px;padding:2px 7px}
/* 「本次跑几节」输入框（2026-11-04）：36px 够放 1~12，不出 spinner 也不挤按钮 */
table.acct-tbl td.c-ops input.sec-n{width:38px;margin-left:3px;padding:2px 4px;
  font-size:13px;text-align:center;border:1px solid var(--line);border-radius:5px;
  vertical-align:middle}
/* 「本次」前缀（2026-11-08）：这个数字是**这一次**跑几节，不是每日额度。
   两个数字都长成输入框，用户设了 4 却看到今日 5 节 → 以为超刷。
   小号灰字，不抢按钮视觉，但让口径一眼可辨。 */
/* G-11② 行内「在跑的迷你卡」（2026-11-08）：不新增列，挂在本节进度格下面。
   节名用省略号不撑宽表格；迷你条复用 .mini-bar。375px 时字号放大到可读。 */
.run-mini{display:flex;align-items:center;gap:5px;margin-top:3px;font-size:11px;
  white-space:nowrap;max-width:190px}
.run-mini-name{overflow:hidden;text-overflow:ellipsis;min-width:0;flex:1;
  color:var(--fg)}
.run-mini-num{color:var(--muted);flex:none}
.run-mini .mini-bar{width:26px;flex:none}
@media (max-width:760px){
  .run-mini{font-size:12px;max-width:150px}
}
table.acct-tbl td.c-ops .sec-n-lab{margin-left:3px;font-size:11px;color:var(--muted);
  vertical-align:middle;white-space:nowrap}
/* 窄屏放大到手指可点（375px 约定） */
@media (max-width:760px){
  table.acct-tbl td.c-ops input.sec-n{width:46px;padding:5px 4px;font-size:14px}
  table.acct-tbl td.c-ops .sec-n-lab{font-size:12px}
}
/* 端口列单行：端口号 + 活/停 标签不折行（用户 2026-11-02 明确要求） */
table.acct-tbl td.c-port{white-space:nowrap}
/* 今日列的数字与迷你条必须同行：折行会让整行高度从 44px 涨到 66px */
table.acct-tbl td.c-today{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
/* 「近24h」标注：跨零点时补一个**独立小字行**（不塞进 nowrap 的主行，
   否则列被撑宽或被 ellipsis 截掉）。主行保持单行，小字另起一行。 */
table.acct-tbl td.c-today .c-r24{display:block;margin-top:1px;
  font-size:11.5px;color:var(--dim);line-height:1.2}
/* 行内小进度条：30px 宽足够看出"快满了" */
.mini-bar{display:inline-block;width:34px;height:6px;border-radius:99px;
  background:#eef0f3;overflow:hidden;vertical-align:middle;margin-left:5px}
.mini-bar i{display:block;height:100%;background:#3fb27f}
.mini-bar i.warn{background:#f2b45c}
/* 浏览器卡的按钮组（2026-11-02 重排；2026-11-06 再排一次）
   ---------------------------------------------------------------
   原来：每组 = 「标签 42px + N 个按钮 flex:1 1 0 均分」。
   侧栏只有 ~350px（主区 8fr / 侧栏 4fr），减内边距后剩 ~320px：
      标签 42 + gap 6 -> 三按钮各 ~90px
      「启动并登录」5 个字约 62px（12.5px 字）勉强塞下，
      但批量行 4 个元素 -> 全被 ellipsis 截成「启动并...」。难读且无主次。
   现在分三层：
     1 .bgrp-title 组标题占**整行**（浏览器/会话/批量 各一行小字），
       不再和按钮抢那 42px -> 每行按钮可用宽度整体变宽；
     2 .bgrp-btn 按钮**两列网格**（flex:1 1 44%），每个约 150px，
       5 个字稳稳单行；元素为奇数时最后一个自动占满整行；
     3 批量行是**次级操作**，用 .bgrp-btn--sub 收一点重量，
       只有「一键启动并学习」保留 primary —— 它才是批量里最该点的那个。
   窄屏（<=760px）单列化 + 38px 高，按 AGENTS 界面约定 2/4。 */
.bgrp{display:flex;align-items:center;flex-wrap:wrap;gap:5px;margin:0 0 7px}
/* 组标题改回**行内小标签**（2026-11-06 第二次返工）：
   上一版让它独占整行 → 3 个组就多出 3 行高度，用户说「内容少了、右侧空间浪费」。
   现在它只是行首一个 36px 的小字标签，和按钮同处一行、不额外占高度。
   ⚠ 与最初版本的差别：宽度从 42px 收到 **auto**（`flex:0 0 auto`），
   并按最长标签（「批量（多账号）」太长 → 改用「批量」，见 HTML）自然对齐。 */
.bgrp-title{flex:0 0 38px;color:var(--dim);font-size:11px;white-space:nowrap;
            line-height:1.4}
/* 按钮按**内容宽度**排、靠左紧凑（2026-11-06 第二次返工）
   ---------------------------------------------------------------
   上一版用 `flex:1 1 44%` 强行两列等宽 → 用户反馈：
   「按钮太大太宽、右侧空间本来就小、原来面板的一些路径都没有了」。
   确实难看：`停止` 两字占半行、`复制命令` 被拉成整行大块。

   这一版：**`flex:0 0 auto`** = 宽 = 文字宽 + padding，**既不拉长也不压缩**；
   一行放不下自动换行。短按钮（停止/检查）自然窄，长按钮自然宽，
   右侧不再有大片空白，高度也降下来（把空间还给下面的 Chrome/profile 路径）。
   需要给按钮留点击区，所以 padding 保持水平 9px；
   万一某个按钮文字特别长（未来新增），`max-width:100%` 保证它不会撑破卡片，
   配合 `min-width:0` + ellipsis 优雅降级。 */
.bgrp-btn{flex:0 0 auto;max-width:100%;min-width:0;padding:4px 9px;
          font-size:12px;white-space:nowrap;overflow:hidden;
          text-overflow:ellipsis}
.bgrp-btn--sub{border:1px solid var(--line);background:#fff;color:var(--txt)}
/* 批量行略降一级：字号更小、边界更柔 */
.bgrp-batch .bgrp-btn{font-size:11.5px;padding:4px 7px}
.bgrp-batch{flex-wrap:wrap}
/* 「已选 N 个」提示（2026-11-06）：
   ⚠ 空着时**完全不占位**（`display:none`），不再像上一版那样常驻一行「未选中」——
   用户说「未选中是做什么，感觉没有用」。只有真选中了才有意义，所以没选中就藏起来，
   把那一行的高度还给按钮（4 个批量按钮因此能挤进一行）。 */
.b-note{flex:1 1 100%;color:var(--dim);font-size:11.5px;margin:1px 0 0;
        white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.b-note:empty{display:none}
@media (max-width:760px){
  /* 手机宽度：一列一个，按钮 38px 高（手指可点） */
  .bgrp-btn{flex:1 1 100%;min-height:38px}
}
/* 右列「账号详情」：常驻卡片（用户 2026-11-02 要求）。
   原来它是 position:fixed 的悬停浮层，跟着鼠标跑、会挡住表格；
   现在固定在浏览器卡下方，随**选中账号**变化，不跟鼠标、不跟滚动。 */
/* 账号详情：上下间距与分隔线由媒体查询里的 .split-side>#acct-side 负责
   （那里还要控 flex 与 min-height），这里只留窄屏也能用的基础值。 */
.acct-side{margin-top:10px;padding-top:10px;border-top:1px solid var(--line)}
.acct-side-head{display:flex;align-items:center;gap:8px;margin:0 0 8px;
                font-size:13px;font-weight:700;color:var(--txt)}
.acct-detail{background:#fafbfc;border:1px solid var(--line);border-radius:8px;
  padding:10px 12px;font-size:12.5px;line-height:1.65;color:var(--txt)}
/* 账号详情（2026-11-02 重做）：只放列表看不到的信息，按小节分组。
   每行「标签左、值右」用 flex 撑开，长值自动换行不撑破右栏。 */
/* 分组标题（用户 2026-11-02：「分级组的标题文字要加组」）：
   加浅底色 + 左侧色条，让「档案 / 自定义字段 / 凭据与运行 / 额度口径」一眼分得开。 */
.acct-detail .dsec{font-size:11.5px;font-weight:700;color:var(--txt);
  letter-spacing:.05em;margin:10px 0 5px;padding:3px 8px;
  background:#eef2f7;border-left:3px solid var(--accent);border-radius:3px}
.acct-detail .dsec:first-child{margin-top:0}
/* 「标签：值」网格：(标签宽自适应|值占其余)，同一组内标签左对齐成一列 */
.acct-detail .dgrid{display:grid;grid-template-columns:max-content minmax(0,1fr);
                    gap:3px 6px;padding:2px 0}
/* 两个短字段一行（年级/学号、自动重登/正在跑） */
.acct-detail .dgrid2{display:grid;
                     grid-template-columns:max-content minmax(0,1fr) max-content minmax(0,1fr);
                     gap:3px 6px;padding:2px 0}
@media (max-width:620px){
  .acct-detail .dgrid2{grid-template-columns:max-content minmax(0,1fr)}
}
/* 标签：加粗、暗色、自动补冒号（用户：「字段要加粗，比如 学校：泉州信息工程学院」） */
.acct-detail .dk{color:var(--dim);font-weight:700;white-space:nowrap}
.acct-detail .dk::after{content:"：";font-weight:400}
.acct-detail .dv{min-width:0;word-break:break-all;color:var(--txt)}
.acct-detail .row2{display:flex;gap:0;flex-wrap:wrap}
.acct-detail b{color:var(--txt)}
.acct-detail .sep{border-top:1px dashed var(--line);margin:6px 0}
/* AI 模型页（2026-11-02 重做）：左栏「厂商与参数」、右栏「该厂商的 Key + 测试」。
   两栏各自是浅底卡片，窄屏自动堆叠。 */
.ai-wrap{display:grid;grid-template-columns:1fr 340px;gap:16px;align-items:start}
@media (max-width:900px){.ai-wrap{grid-template-columns:1fr}}
.ai-panel{min-width:0;padding:14px 16px;background:#fafbfc;
          border:1px solid var(--line);border-radius:10px}
.ai-panel-key{background:#f7f9fc}
.ai-ptitle{display:flex;align-items:center;gap:8px;margin:0 0 12px;
           font-size:13px;font-weight:700;color:var(--txt);
           padding-bottom:7px;border-bottom:1px solid var(--line)}
.ai-row{display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin:0 0 12px}
.ai-row select{font:inherit;border:1px solid var(--line);border-radius:6px;
  background:#fff;padding:6px 10px;cursor:pointer;min-width:150px;flex:1 1 150px}
.ai-grid{display:grid;grid-template-columns:1fr;gap:10px}
.ai-f{display:flex;flex-direction:column;gap:3px;min-width:0}
.ai-lab{color:var(--dim);font-size:12.5px;white-space:nowrap;font-weight:600}
.ai-f input,.ai-panel-key input{font:inherit;border:1px solid var(--line);
  border-radius:6px;padding:7px 10px;width:100%;box-sizing:border-box}
/* 输入框 + 小按钮同一行（模型「拉取」用） */
.ai-inline{display:flex;gap:6px;align-items:center}
.ai-inline input{flex:1 1 auto;min-width:0}
.ai-inline button{flex:0 0 auto}
/* Key 卡片里的按钮组 */
.ai-btns{display:flex;gap:6px;margin-top:8px}
.ai-btns button{flex:1 1 auto}
/* 测试连通区块 */
.ai-test{margin-top:14px;padding-top:12px;border-top:1px dashed var(--line)}
.ai-testmsg{margin-top:8px;font-size:12.5px;line-height:1.5;min-height:1em;
            padding:0;border-radius:6px;word-break:break-all}
.ai-testmsg.ok{color:var(--ok);background:#eef8f3;padding:7px 9px;
               border:1px solid #c6e6da}
.ai-testmsg.bad{color:var(--bad);background:#fdf2f1;padding:7px 9px;
                border:1px solid #f0c0bb}
.ai-hint{color:var(--dim);font-size:12px;line-height:1.5;margin-top:8px}
/* 状态圆点（替代被删掉的「状态」列）：★不占列宽，放在账号名前 */
table.acct-tbl .sdot{display:inline-block;width:7px;height:7px;border-radius:50%;
  margin-right:5px;vertical-align:middle;background:#d9dce1}
table.acct-tbl .sdot.running{background:#3fb27f;box-shadow:0 0 0 2px #e3f4ec}
table.acct-tbl .sdot.full{background:#f2b45c;box-shadow:0 0 0 2px #fdf1e0}
table.acct-tbl .sdot.off{background:#c3c8d0}
/* 会话行末尾的登录状态（用户 2026-11-02：放到「会话」那一行）：
   不参与等宽分配，靠右紧贴按钮。 */
.b-login{flex:0 0 auto;display:flex;align-items:center;margin-left:2px;
          min-width:0;overflow:hidden}
.b-login .tag{font-size:12px;padding:2px 8px;white-space:nowrap;
              overflow:hidden;text-overflow:ellipsis;max-width:110px}
/* 标签真的放不下时（极窄），按钮先收缩，标签最后才省略 */
.bgrp .bgrp-btn{min-width:56px}

/* 浏览器状态标签：三枚排成一行不换行（用户 2026-11-02 截图要求）。
   右栏内容约 365px，三枚约 300px，够放；真的不够时横向裁切而不是折行。 */
.b-tags{display:flex;gap:5px;align-items:center;flex-wrap:nowrap;
        overflow:hidden;margin:0 0 8px}
.b-tags .tag{flex:0 0 auto;font-size:12px;padding:2px 8px;white-space:nowrap}
/* 第一枚（cdp / managed）允许收缩并省略，保证后两枚始终可见 */
.b-tags .tag:first-child{flex:0 1 auto;overflow:hidden;text-overflow:ellipsis}
/* 持久提示条：启动浏览器 / 刷新节列表的长结果放这里。
   toast 只停 7 秒，用户回来看就没了（2026-11-03）。
   ⚠ 必须 `grid-column:1/-1` —— `<main>` 是 12 栏网格，不写就会缩成
   ~90px 的一列，中文竖排成一溜（用户 2026-11-03 截图指出）。 */
.b-notice{grid-column:1/-1;margin:0 0 10px;padding:8px 10px;border:1px solid var(--line);
  border-left:3px solid var(--accent);border-radius:8px;background:#f7f9fc;
  font-size:13px;line-height:1.5;white-space:pre-wrap;word-break:break-word;
  writing-mode:horizontal-tb}
.b-notice[hidden]{display:none}
.b-notice.bad{border-left-color:var(--bad,#c0392b);background:#fdf3f2}
.b-notice button{margin-left:8px}
/* 浏览器卡的紧凑信息区：短项并排三列，长项各占一行并截断。
   原来 6 行竖表把整张卡撑到 396px，右侧一长条空白（实测 6 个账号时差 1116px）。 */
.binfo{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));
       gap:8px 14px;margin:2px 0 8px}
.binfo .bi{display:flex;flex-direction:column;gap:2px;min-width:0}
.binfo .k{color:var(--dim);font-size:12.5px;white-space:nowrap}
.binfo .v{font-size:13.5px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.bi-line{display:flex;gap:10px;font-size:13.5px;padding:4px 0;
         border-top:1px dashed var(--line);min-width:0}
.bi-line .k{color:var(--dim);white-space:nowrap;flex:0 0 84px}
.bi-line .v{flex:1 1 auto;min-width:0;overflow:hidden;text-overflow:ellipsis;
            white-space:nowrap}
/* 路径行（Chrome / profile）：整行 + 换行显示，避免被截成 "...\Google\C..." */
.bi-line.path{align-items:flex-start}
.bi-line.path .v{white-space:normal;overflow:visible;text-overflow:clip;
                 word-break:break-all;line-height:1.4}
select,button{font:inherit;border:1px solid var(--line);border-radius:6px;
              background:#fff;padding:5px 12px;cursor:pointer;
              transition:background .12s,border-color .12s}
button:hover:not(:disabled){border-color:var(--accent);color:var(--accent);background:#f5f9ff}
/* 按钮三档：primary 主操作 / 默认 ghost / danger 弱化为白底红字 */
button.primary{background:var(--accent);border-color:var(--accent);color:#fff}
button.primary:hover:not(:disabled){background:#1a5fd0;color:#fff}
button.danger{color:var(--bad);border-color:#f0c0bb}
button.danger:hover:not(:disabled){border-color:var(--bad);color:var(--bad);
                                 background:#fff5f4}
button:disabled{opacity:.45;cursor:not-allowed}
.card-head{display:flex;align-items:flex-start;justify-content:space-between;
           gap:10px;flex-wrap:wrap;margin-bottom:2px}
.toolbar{display:flex;gap:6px;align-items:center;flex-wrap:wrap;justify-content:flex-end}
table{width:100%;border-collapse:collapse;font-size:14px}
th,td{padding:8px 10px;border-bottom:1px solid var(--line);text-align:left;vertical-align:top}
/* 节列表：节名列占剩余空间、其余列按内容宽度 → 长节名换行时其他列不被挤扁 */
/* ⚠ 2026-12-09 改 auto -> fixed：auto 会把余量全分给内容最长的节名列，
   导致「节名只 10 来个字却占 75% 宽、右侧大片空白」（用户实拍）。
   列宽在下方「节列表列宽」段显式给。 */
details.blk>.body table{table-layout:fixed;width:100%}
/* ⚠ 2026-12-09 删掉 `td:first-child{width:auto}`：
   它在 `table-layout:fixed` 下等于「节名列吃掉所有剩余空间」，
   正好和下方显式列宽规则冲突 —— 用户实拍「节的列还是太宽」就是它。
   现在节名宽度由下方「节列表列宽」段按百分比指定。 */
/* 「操作」列按内容宽度（节名列占剩余空间 → 长节名换行时其他列不被挤扁）。
   ⚠ 只约束**最后一列**；早先把「练习」列也按内容宽度，结果它被压窄、
   「可做 #15263」折成两行（2026-11-03 截图）。 */
/* ⚠ 2026-12-09 删掉 `width:1%`：它会把「已完成」区的练习列（最后一列）
   压成 1%，即使我加 !important 也导致表头/数据宽度打架（用户实拍
   「练习列太近、挤在一起」）。宽度交给下方「节列表列宽」段；
   **只保留 nowrap**（防「做练习」按钮折行）。 */
details.blk>.body table th:last-child,details.blk>.body table td:last-child{
  white-space:nowrap}
/* ============ 节列表列宽（2026-12-09）============
   ⚠ **必须放在上面的 `:last-child{width:1%}` 之后** ——
   那条 `td:last-child{width:1%}` 会覆盖本段任何 width 声明
   （同优先级 0,3,1，且它在前面；我第一版把列宽放在文件后面一处
   完全不同的位置，结果被这条吃掉，用户截图里「学时和练习挤在最右边」就是它）。

   用户 2026-12-09 实拍两个问题：
     · 「节的列太宽，节与学时之间距离隔得太宽」-> 根因 table-layout:auto
       把余量全给内容最长的节名列（只 8~20 字符却占约 75%）
     · 「学时与练习之间列宽太窄」-> 练习列没给足
   解决：table-layout:fixed + 显式百分比。 */
/* 待学区（5 列：节/学时/状态/练习/操作） */
details.blk.todo>.body th:nth-child(1),
details.blk.todo>.body td:nth-child(1){width:26%}
details.blk.todo>.body th:nth-child(2),
details.blk.todo>.body td:nth-child(2){width:14%}
details.blk.todo>.body th:nth-child(3),
details.blk.todo>.body td:nth-child(3){width:12%}
details.blk.todo>.body th:nth-child(4),
details.blk.todo>.body td:nth-child(4){width:24%}
details.blk.todo>.body th:nth-child(5),
details.blk.todo>.body td:nth-child(5){width:24%}
/* 已完成区（3 列：节/学时/练习）—— 练习列含「做练习」按钮，给足 38% */
details.blk:not(.todo)>.body th:nth-child(1),
details.blk:not(.todo)>.body td:nth-child(1){width:30%}
details.blk:not(.todo)>.body th:nth-child(2),
details.blk:not(.todo)>.body td:nth-child(2){width:18%}
details.blk:not(.todo)>.body th:nth-child(3),
details.blk:not(.todo)>.body td:nth-child(3){width:52%}
/* 节名过长时省略号，不撑破固定列宽 */
details.blk>.body td:nth-child(1){overflow:hidden;text-overflow:ellipsis;
                                  white-space:nowrap}
/* 练习列整体一行：「可做 #15263」不许折行 */
details.blk>.body table td:nth-last-child(2){white-space:nowrap}
/* 表格底部不留空：最后一行不画下边框（原来多出一条像空行） */
details.blk>.body table tr:last-child td{border-bottom:0}
/* 表格底部贴住容器：.table-wrap 自身不留 padding/border（原来底部有一条空白带） */
details.blk>.body .table-wrap{background:transparent}
th{color:var(--dim);font-weight:600;font-size:13px;white-space:nowrap}
th.num{text-align:right}
td.num{font-variant-numeric:tabular-nums;white-space:nowrap;text-align:right}
/* ⚠ 2026-12-09 用户要求「表头要对应所对的列」：节表格的「学时」表头文字很长
   （「学时（已学/要求）」9 个字），右对齐后左边空出一大块，视觉上像没对准数据。
   **只在节表格（details.blk）里**改成居中 —— 账号表格等其它表保持右对齐
   （数字右对齐便于比较大小，那里列内容都短，不存在这个问题）。 */
details.blk>.body th.num,
details.blk>.body td.num{text-align:center}
details.blk>.body th,details.blk>.body td{text-align:center}
/* 但「节名」列必须左对齐 —— 名字居中会参差不齐，最难读 */
details.blk>.body th:first-child,
details.blk>.body td:first-child{text-align:left}
tr:last-child td{border-bottom:0}
/* 表头吸顶：表格裹一层 .table-wrap 才生效，长表格滚动时列名不丢 */
.table-wrap{overflow:auto;max-height:520px;border:1px solid var(--line);border-radius:8px}
.table-wrap thead th{position:sticky;top:0;z-index:1;background:#fafbfc;
                     box-shadow:inset 0 -1px 0 var(--line)}
tbody tr:hover{background:#f7f9fc}
/* 行首 3px 状态色条：已完成绿 / 学习中琥珀 / 未学灰 */
/* 做过练习的行整行浅绿（2026-12-08 用户要「再加 C 高亮整行」）。
   用 background 而不是改左边色条：色条已表达「学习状态」（done/learning/none），
   练习记录是**另一个维度**，两者可以同时成立。
   ⚠ 必须比 hover 更靠后或用 !important 级别的具体度 —— 这里用 tr.s-tried 的
   双类选择器，具体度高于单类 hover，不会被覆盖。 */
tr.s-tried{background:#f0f9f0}
tr.s-tried:hover{background:#e6f4e6}
/* 「刚做完」闪一下（2026-12-09 用户要求定位到刚操作的那节）。
   与 s-tried 的常驻浅绿区分：这个是**短暂动画**，1.6 秒后由 JS 移除 class。
   用 outline 而不是再改 background —— outline 不参与布局、不打架。 */
@keyframes s-flash-kf{
  0%   {outline:2px solid #4a9d6e; outline-offset:-2px}
  50%  {outline:2px solid #7fd1a0; outline-offset:-2px}
  100% {outline:2px solid transparent; outline-offset:-2px}
}
tr.s-flash{animation:s-flash-kf 1.6s ease-out}
tr.s-done td:first-child{box-shadow:inset 3px 0 0 #86c9ac}
tr.s-learn td:first-child{box-shadow:inset 3px 0 0 #f2c272}
tr.s-none td:first-child{box-shadow:inset 3px 0 0 #d9dce1}
/* 多课程/多章节时的分组小标题行 */
tr.grp td{background:#f7f8fa;color:var(--dim);font-size:12px;font-weight:600}
/* 日志记录区的子标题（运行日志 / 操作记录） */
/* G-8 待确认清单（2026-11-11）：告诉用户「哪个章节哪一题出问题」。
   要显眼但不红色报警——它是「需人核对」，不是「出错」。 */
.pending-box{margin-top:10px;padding:8px 10px;border:1px solid #e6c98a;
  border-radius:8px;background:#fffdf5}
.pending-head{display:flex;align-items:center;gap:8px;flex-wrap:wrap;
  margin-bottom:6px;font-size:12.5px}
.pending-box .stem{display:inline-block;max-width:320px;overflow:hidden;
  text-overflow:ellipsis;white-space:nowrap;vertical-align:bottom}
@media (max-width:760px){
  .pending-box .stem{max-width:160px}
  .pending-head{font-size:13px}
}
.ops-sub{font-size:12.5px;font-weight:700;color:var(--txt);margin:12px 0 6px;
         padding-bottom:4px;border-bottom:1px dashed var(--line);
         letter-spacing:.04em}
.ops-sub:first-of-type{margin-top:2px}
/* T5 日志工具条：窄屏换行，不靠横向滚动（375px 约定） */
.log-tools{float:right;display:inline-flex;gap:6px;align-items:center;
  font-weight:400;letter-spacing:0;flex-wrap:wrap}
.log-tools select{font-size:12px;padding:2px 6px;border:1px solid var(--line);
  border-radius:5px;background:var(--bg);color:var(--txt)}
@media (max-width:760px){
  .log-tools{float:none;display:flex;margin-top:6px}
  .log-tools select{font-size:13px;padding:5px 8px}
  .log-tools #log-filter-q{width:96px;font-size:13px;padding:5px 8px}
}
/* 运行日志容器（2026-11-04 用户要求「高度调大些」「自动滚到最新」）：
   - 原来没有固定高度，日志一长整页被撑得很高；
   - 现在给 52vh 上限 + 内部滚动，默认**滚到底部看最新一行**；
   - `scroll-behavior:smooth` 让 4 秒一次的重绘不至于跳得生硬。 */
/* 高度（2026-11-28 用户要求「把运行日志区域的显示高度增加一些，方便查看」）：
   原来是 min(52vh,520px)，看几行就要滚，尤其多账号合并流时很局促。
   现在放到 min(72vh,900px)——常见的 1080p 屏能显示约 500px 内容（≈26 行），
   1280x800 这类小屏也能到 ~46vh。仍保留内部滚动，不把整页撑爆。 */
#runlog{max-height:min(72vh,900px);overflow-y:auto;scrollbar-width:thin;
  background:#fafbfc;border:1px solid var(--line);border-radius:8px;
  padding:8px 10px}
/* ⚠ 2026-11-28 用户实拍：「运行日志这个高度没有变化」——因为我之前只把外层
   `#runlog` 的 max-height 调大了，但真正显示日志的 `<pre>` 有**全局**
   `pre{max-height:150px}`（约 6 行），把高度又卡住了。
   这里用 `#runlog pre` 精确覆盖（只影响运行日志这一块，不动别处的 <pre>），
   让 pre 撑满外层容器；外层已有 max-height + overflow-y，滚动仍由外层负责。 */
#runlog pre{margin:0;font-size:12.5px;line-height:1.5;white-space:pre-wrap;
  word-break:break-word;max-height:none;overflow:visible}
/* 「最新在上」的说明：一行小字，不占地方（2026-11-04） */
.runlog-hint{font-size:11.5px;color:var(--dim);margin:0 0 4px;
  padding-bottom:3px;border-bottom:1px dashed var(--line)}
@media (max-width:760px){ #runlog{max-height:56vh} }
/* 「任务已结束，这是最后一次输出」提示条（2026-11-03 用户要求保留日志回看）：
   绿色左边框 + 淡绿底，和「正在跑」区分开，一眼看出这不是实时输出。 */
.runlog-done{margin:0 0 6px;padding:5px 9px;border-radius:6px;
  background:#e9f6f0;border-left:3px solid #4a9d78;color:#2f6b52;
  font-size:12.5px;line-height:1.45}
/* 日志标题里的**账号徽标**（2026-11-07 用户：「看不出是谁的日志」）：
   多账号同时跑时一眼分清。底色区分、代号用小字跟在后面。 */
.runlog-who{display:inline-flex;align-items:center;gap:5px;
  padding:1px 8px;border-radius:10px;background:#eef4ff;color:#1a5fd0;
  font-weight:700;font-size:12.5px;margin-right:6px}
.runlog-lab{font-weight:400;font-size:11px;color:#5b7cb0;
  background:#fff;padding:0 5px;border-radius:8px}
.runlog-kind{display:inline-block;padding:1px 6px;border-radius:8px;
  background:#f1f3f6;color:#666;font-size:11.5px;margin-right:6px}
/* 操作记录的前四列（时间/账号/动作/结果）不折行，把余量全留给详情。
   ⚠ 2026-11-24 加了「账号」列，选择器从 -n+3 改成 -n+4；漏改会让「动作」被压成竖条。 */
#ops td:nth-child(-n+4){white-space:nowrap}
/* 两条进度条（节数 / 学时）：纯 div，不引图表库 */
.bars{display:flex;flex-wrap:wrap;gap:16px;margin:0 0 12px}
.bar{flex:1 1 240px;min-width:200px}
.bar .lab{display:flex;justify-content:space-between;gap:8px;font-size:13px;color:var(--dim);
          margin-bottom:5px}
.bar .lab b{color:var(--txt);font-size:15px;font-variant-numeric:tabular-nums}
.bar .track{height:10px;background:#eef0f3;border-radius:99px;overflow:hidden}
.bar .fill{height:100%;background:linear-gradient(90deg,#3fb27f,#12805c);border-radius:99px;
           transition:width .3s}
.bar .fill.warn{background:linear-gradient(90deg,#f2b45c,#a86200)}
/* 两个分区：待学（默认展开）/ 已完成（默认折叠）；折叠状态记在 JS 里，轮询重绘能还原 */
details.blk{border:1px solid var(--line);border-radius:8px;margin-top:10px;overflow:hidden}
details.blk>summary{cursor:pointer;padding:10px 12px;background:#fafbfc;font-size:14px;
                    display:flex;align-items:center;gap:8px;list-style:none;user-select:none}
details.blk>summary::-webkit-details-marker{display:none}
details.blk>summary::before{content:"\25B8";color:var(--dim);font-size:11px}
details.blk[open]>summary::before{content:"\25BE"}
details.blk.todo>summary{background:#fffaf2;color:var(--warn)}
details.blk>summary .sum{margin-left:auto;color:var(--dim);font-size:13px}
/* 两个列表很长时的纵向滚动（2026-11-03 用户问「待学/已完成太长怎么办」）。
   加滚动条、不分页：分页要维护页码状态，而这页 4 秒轮询重绘会重置翻页。
   ⚠ **滚动容器必须是 .table-wrap 自己**，不能是外层 .body：
   thead 的 sticky 只在**最近的滚动祖先**是表格容器时生效；.body 滚动而
   .table-wrap 是 overflow:visible 时，表头会随内容滚走、被第一行盖住
   （2026-11-03 用户实拍：「表头和第一行叠在一起」）。
   所以：.body 不滚、.table-wrap 滚 → 表头吸顶、行距正常。 */
details.blk>.body{padding:0 10px 10px}
details.blk>.body .table-wrap{max-height:min(52vh,420px);overflow:auto;
                                border:0;border-radius:0}
/* ⚠ 2026-12-09 改：原来是 `min-width:520px`，**这就是「已完成」列表出现水平滚动条的真凶**。
   `
   覆盖顺序问题：我昨晚在窄屏 @media 区（L137-142）加了 `min-width:0` 想覆盖它，
   但**这条在主样式里、位置更靠后，CSS 同优先级后者优先** → 我的覆盖被它吃掉，
   所以昨晚那次修改**从来没生效**（用户今天仍在报横滑条）。

   现在从源头改：主样式给自适应，窄屏保底交给 `@media (max-width:760px)`
   里的 `min-width:440px`（L131）。
   分工由此清晰：
     宽屏(≥761px) → min-width:0 + width:100%  自适应铺满，无横滑
     窄屏(≤760px) → min-width:440px           仍可横滑（AGENTS 375px 要求） */
details.blk>.body .table-wrap table{min-width:0;width:100%;table-layout:fixed}
/* ⚠ 2026-12-09 用户实拍：改成单列后「节的列太宽，节与学时之间距离隔得太宽」——
   根因是 `table-layout:auto`：浏览器把剩余宽度**全分给内容最长的「节名」列**，
   节名只有 8~20 字符却占了约 75%，右侧大片空白，学时/练习被挤到最右边。
   改为 `table-layout:fixed` + 显式列宽：宽度按比例固定，不再由内容撑。

   ## 列宽怎么定的（2026-12-09 按用户反馈两次调整后的**最终值**）
   · 待学区 5 列：节 26% / 学时 14% / 状态 12% / 练习 24% / 操作 24%
   · 已完成区 3 列：节 30% / 学时 18% / 练习 52%（练习列含「做练习」按钮）
   ⚠ 用 `:nth-child` 按列序给宽 —— 两区列数不同，靠 `details.blk` 的子类区分不了，
     所以按「第几个 td」适配：3 列时 nth-child(3) 是练习；5 列时 nth-child(3) 是状态。
     两条规则用不同的父级选择器区分（`.blk` = 已完成，`.blk.todo` = 待学）。 */
/* 列宽规则见下方「节列表列宽」段（必须放在 :last-child 规则之后才生效） */
/* 行内元素不换行：按钮（做练习/学这节）曾被挤成两行「学这/节」，撑得行距忽高忽低 */
details.blk>.body td button{white-space:nowrap}
/* ⚠ 2026-12-09 删掉两条**残留的旧规则**：
   ① `td:nth-child(1){min-width:180px}` —— 在 `table-layout:fixed` 下会和
      下方百分比列宽打架（节名列被撑到至少 180px，比例失效）
   ② `td:last-child{white-space:nowrap;width:1%}` —— **这一条才是列宽一直
      改不动的真凶**：它位置比上面的列宽规则更靠后，把「已完成」区最后一列
      （练习列）压成 1%，用户实拍「学时与练习太近」就是它。
      我上面删过一次同名规则，但文件里还有这一份，漏了。
   **只保留 nowrap**（防「做练习」按钮折行），宽度交给百分比规则。 */
details.blk>.body td:last-child{white-space:nowrap}
/* 行高整齐：单元格垂直居中（原来 top 对齐 + 按钮两行 → 行高参差） */
details.blk>.body th,details.blk>.body td{vertical-align:middle;padding:7px 6px}
/* ⚠ 2026-12-09 改：左右 padding 10px -> 6px。4 列共省 32px，
   配合练习列标签缩短（170px -> 60px）彻底消掉「已完成」列表的横滑条。
   纵向仍是 7px（行高不变，不制造「行距忽高忽低」）。 */
/* 折叠标题与表格之间别留大片空白（用户 2026-11-03：「节标题和待学这行还有间距」） */
details.blk>summary{padding:8px 12px}
.tag{display:inline-block;padding:2px 8px;border-radius:99px;font-size:12.5px;
     border:1px solid transparent;white-space:nowrap}
.t-done{background:#e6f4ef;color:var(--ok);border-color:#c6e6da}
.t-learn{background:#fff4e5;color:var(--warn);border-color:#f3ddbc}
.t-none{background:#f0f1f3;color:var(--dim);border-color:#e3e6eb}
.t-bank{background:#e6f4ef;color:var(--ok);border-color:#c6e6da}
.t-ai{background:#e8f0fe;color:var(--accent);border-color:#cddffb}
.t-low{background:#fff4e5;color:var(--warn);border-color:#f3ddbc}
.stem{color:var(--txt);max-width:420px;overflow:hidden;text-overflow:ellipsis;
      white-space:nowrap;display:block}
.ans{font-weight:600}
.muted{color:var(--dim);font-size:12.5px}
.row{display:flex;gap:8px;align-items:center;flex-wrap:wrap}
.job{display:flex;gap:10px;align-items:center;padding:6px 0;border-bottom:1px dashed var(--line)}
.job:last-child{border-bottom:0}
pre{background:#0f1115;color:#c9d1d9;padding:10px 12px;border-radius:6px;overflow:auto;
    font-size:12.5px;margin:8px 0 0;max-height:150px}
#toast{position:fixed;right:18px;bottom:18px;display:flex;flex-direction:column;gap:8px;z-index:99}
.toast{background:#1f2328;color:#fff;padding:8px 14px;border-radius:6px;font-size:13px;
       max-width:420px;box-shadow:0 4px 14px rgba(0,0,0,.18)}
.toast.bad{background:var(--bad)}
.empty{color:var(--dim);font-size:14px;padding:10px 0}
/* 账号编辑对话框：原生 <dialog>，不引任何 UI 库（单文件 exe 不能带静态资源） */
dialog{border:1px solid var(--line);border-radius:12px;padding:0;max-width:520px;width:92%;
       box-shadow:0 12px 40px rgba(16,24,40,.18)}
dialog::backdrop{background:rgba(16,24,40,.32)}
.dlg-head{display:flex;align-items:center;justify-content:space-between;gap:10px;
          padding:14px 18px;border-bottom:1px solid var(--line)}
.dlg-head b{font-size:16px}
.dlg-body{padding:14px 18px}
.dlg-foot{display:flex;gap:8px;justify-content:flex-end;padding:12px 18px;
          border-top:1px solid var(--line);background:#fafbfc}
.fld{display:grid;grid-template-columns:96px 1fr;gap:6px 12px;align-items:center;
     margin-bottom:10px;font-size:14px}
.fld>label{color:var(--dim);text-align:right;white-space:nowrap}
.fld input[type=text],.fld input[type=number],.fld input[type=password]{
  font:inherit;border:1px solid var(--line);border-radius:6px;padding:6px 10px;width:100%}
.fld .hint{grid-column:2;color:var(--dim);font-size:12.5px;line-height:1.45}
button.mini{padding:3px 9px;font-size:13px}
</style>
</head>
<body>
<header>
  <h1>第二平台控制台 <span class="muted" style="font-weight:400;font-size:12px">v2026-11-02Z4</span></h1>
  <!-- 账号切换器（2026-11-02 替换原来的 <select>）：账号多时原下拉会很长，
       改成「当前账号按钮 + 可搜索弹层」。 -->
  <div class="asw" id="asw">
    <button type="button" class="asw-btn" id="asw-btn" onclick="toggleAsw()"
            aria-haspopup="listbox" aria-expanded="false" title="切换账号（可搜索）">
      <span id="asw-name">—</span><span class="asw-caret">▾</span>
    </button>
    <div class="asw-pop" id="asw-pop" hidden>
      <input id="asw-q" type="search" placeholder="搜索代号 / 显示名…"
             autocomplete="off" oninput="renderAswList()">
      <div class="asw-list" id="asw-list" role="listbox"></div>
    </div>
  </div>
  <span class="muted" id="pager"></span>
  <span style="flex:1"></span>
  <span class="muted" id="clock"></span>
</header>
<main>
  <!-- ============================================================ 整页级 TAB
       用户 2026-11-02 明确要求：TAB 必须占**整个区域**，不是只占账号列表那 9 栏。
       所以 TAB 条跨整宽，三个面板各自独占整行。
       原来 TAB 条右边的「＋ 新增账号」已移除——它与「账号设置」页签语义重复。 -->
  <nav class="pagetabs" role="tablist">
    <button type="button" id="tab-btn-accounts" class="on" role="tab"
      aria-controls="view-accounts" onclick="showTab('accounts')">账号与任务</button>
    <button type="button" id="tab-btn-account" role="tab"
      aria-controls="view-account" onclick="showTab('account')">账号设置</button>
    <button type="button" id="tab-btn-ai" role="tab"
      aria-controls="view-ai" onclick="showTab('ai')">AI 模型</button>
  </nav>

  <!-- 全局持久提示条（2026-11-03）：启动浏览器 / 刷新节列表的**长结果**放这里。
       toast 只停 7 秒，用户回来看就没了；这类结果往往带「接下来该做什么」。 -->
  <div id="notice" class="b-notice" hidden></div>

  <!-- ------------------------------------------------ 视图 1：账号与任务（整行） -->
  <section id="view-accounts" class="pageview on bare" role="tabpanel">
    <div class="split">
      <div class="split-main">
        <div class="view-head">
          <h2>账号与任务 <span class="muted" id="accounts-meta"></span></h2>
          <button class="primary mini" type="button" onclick="newAccount()"
            title="切到「账号设置」并清空表单，填写新账号">＋ 新增账号</button>
        </div>


    
    <div class="acct-tools">
      <input id="acct-q" type="search" placeholder="搜索账号…"
             title="可搜：名称 / 代号 / 端口 / 学校 / 学号 / 自定义字段（命中会高亮）"
             autocomplete="off">
      <select id="acct-status" title="按状态筛选">
        <option value="">状态：全部</option>
        <option value="running">运行中</option>
        <option value="idle">空闲</option>
        <option value="off">已停用</option>
        <option value="full">额度用完</option>
      </select>
      <select id="acct-port" title="按端口是否监听筛选">
        <option value="">端口：全部</option>
        <option value="alive">活着</option>
        <option value="dead">未监听</option>
      </select>
      <select id="acct-cred" title="按是否配置账号密码筛选">
        <option value="">凭据：全部</option>
        <option value="yes">已配置</option>
        <option value="no">未配置</option>
      </select>
      <span class="chips">
        <button class="mini" type="button" onclick="quickFilter('running')">运行中</button>
        <button class="mini" type="button" onclick="quickFilter('full')">额度用完</button>
        <button class="mini" type="button" onclick="quickFilter('dead')">端口没开</button>
        <button class="mini" type="button" onclick="quickFilter('noconf')">无凭据</button>
        <button class="mini" type="button" onclick="clearFilter()">清空</button>
      </span>
    </div>
    <div class="acct-batch" id="acct-batch"></div>
    <div id="accounts"></div>
      </div><!-- /.split-main -->
      <aside class="split-side">

    <div class="card-head">
      <h2>浏览器与会话 <span class="muted" id="browser-meta"></span></h2>
    </div>
    <!-- 按钮布局（2026-11-02 初排 → 2026-11-06 两轮返工）
         ① 初排「42px 标签 + 按钮均分」：侧栏仅 ~320px，批量行 4 元素各 ~65px
            而「一键启动并学习」要 88px → 全被截断。
         ② 第一轮改成「组标题占整行 + 两列等宽」：不截断了，但**过头了** —
            `停止` 两字也占半行、`复制命令` 拉成整行大块，3 个标题又多吃 3 行高度，
            用户反馈「按钮太大太宽、右侧空间本来就小、路径都不见了」。
         ③ 本轮（定稿）：**组标题回到行首小标签**（不额外占高度），
            **按钮按文字宽度紧凑排列**（`flex:0 0 auto`），一行放不下才换行。
            短按钮自然窄、长按钮自然宽，右侧不再浪费，纵向也不撑高 -->
    <div class="bgrp">
      <span class="bgrp-title">浏览器</span>
      <button id="btn-bstart" class="bgrp-btn primary" onclick="startBrowser()"
        title="用本账号的端口与 profile 目录拉起 Chrome，并自动注入登录态快照（一键可用）">启动并登录</button>
      <button id="btn-bstop" class="bgrp-btn danger" onclick="stopBrowser()"
        title="只停面板自己拉起的那个 Chrome">停止</button>
      <button id="btn-bcopy" class="bgrp-btn bgrp-btn--sub" type="button" onclick="copyChromeCmd()"
        title="复制该账号的 Chrome 启动命令（面板在非交互会话里无法启动 GUI 程序时用）">复制命令</button>
      <!-- 账号密码状态放在浏览器这一行（用户 2026-11-02 建议），与「已登录」在会话行对称 -->
      <span class="b-login" id="b-cred"></span>
    </div>
    <div class="bgrp">
      <span class="bgrp-title">会话</span>
      <button id="btn-scheck" class="bgrp-btn" onclick="checkSession()"
        title="访问平台一次，确认当前账号的登录态是否有效">检查</button>
      <button id="btn-srestore" class="bgrp-btn" onclick="restoreSession()"
        title="把本账号的登录态快照注入当前 Chrome（零密码）">恢复登录</button>
      <button id="btn-rlogin" class="bgrp-btn" onclick="reloginSession()"
        title="用本账号的账号密码填表登录一次；遇验证码立即停、转人工">重新登录</button>
      <!-- 登录状态放在会话这一行（用户 2026-11-02 要求，语义也属于"会话"） -->
      <span class="b-login" id="b-login"></span>
    </div>
    <!-- 批量操作（2026-11-06 用户：「如果是有多个账号，右侧栏的浏览器与会话可以
         一键启动多个账号吗…一个一个去点启动并登录，那也挺麻烦的，是否可以优化？」）：
         本卡片直接给出多选 + 三个组合动作，不必先跑到表格里勾选。
         ⚠ 「一键启动并学习」是最有用那个：起浏览器 → 等端口活 → 自动开始学习。
         标签缩短成「批量」让三行左边缘对齐（detail 在 title 里）。 -->
    <div class="bgrp bgrp-batch">
      <span class="bgrp-title" title="批量：对多个账号一起操作（勾选在表格最左侧复选框）">批量</span>
      <button id="btn-ball" class="bgrp-btn bgrp-btn--sub" type="button" onclick="batchSelectAll()"
        title="选中当前筛选里可见、且浏览器没开或没在跑的账号（再点一次取消）">全选</button>
      <button id="btn-bstudy" class="bgrp-btn primary" type="button"
        onclick="batchBrowserAction('start-and-study')"
        title="一键：起浏览器 → 等端口就绪 → 开始**看视频**（不是做练习；做练习请点节列表里的「做练习」，每节需视频学完才解锁）。每个约 10~40 秒">启动并看视频</button>
      <button id="btn-bbrowser" class="bgrp-btn bgrp-btn--sub" type="button"
        onclick="batchBrowserAction('start-browser')"
        title="只启动浏览器（不开始学习）：为选中的账号逐个拉起 Chrome，每个约 10~40 秒">只启浏览器</button>
      <button id="btn-bstopall" class="bgrp-btn bgrp-btn--sub" type="button"
        onclick="batchBrowserAction('stop')"
        title="停掉选中账号的学习任务（没在跑的会跳过，不算失败）">停止</button>
      <span class="b-note" id="b-batch-note"></span>
    </div>
    <div id="browser"></div>

    <!-- 当前账号详情：随**选中账号**变化，鼠标悬停某行时临时预览那一行 -->
    <div class="acct-side" id="acct-side">
      <div class="acct-side-head">账号详情 <span class="muted" id="acct-side-meta"></span></div>
      <div class="acct-detail" id="acct-detail"></div>
    </div>
      </aside>
    </div>
  

    <!-- 下面三块属于「账号与任务」，所以放在这个视图内部：
         切到别的 TAB 时一起隐藏（用户 2026-11-02 要求）。 -->
  <!-- 学习进度：待学 / 已完成两个分区 + 两条进度条，见 renderSections -->
  <section id="sec-sections">
    <div class="card-head">
      <h2>学习进度 <span class="muted" id="sec-meta"></span></h2>
      <div class="toolbar">
        <!-- 课程切换（2026-11-03）：缓存按课分开，面板只显示一份会永远停在旧课 -->
        <select id="sel-course" onchange="pickCourse(this.value)"
                title="切换要看哪门课的进度"></select>
        <button id="btn-secrefresh" onclick="refreshSections()"
          title="重新读整个课程（含翻页），约 1 分钟">刷新节列表</button>
      </div>
    </div>
    <div id="sections"></div>
  </section>

  <section id="sec-work">
    <h2>本次作答 <span class="muted" id="work-meta"></span></h2>
    <div id="work"></div>
  </section>

  <!-- 日志记录（用户 2026-11-02：「操作记录是不是要改为日志记录」+
       「黑色的刷课进程记录要不要放在这块区域单独一块」）：
       上半 = 当前账号任务的运行日志（4 秒轮询实时尾巴）；下半 = 操作记录表。 -->
  <section id="sec-ops">
    <h2>日志记录</h2>
    <div class="ops-sub">运行日志 <span class="muted" id="runlog-meta"></span>
      <!-- T5（2026-11-08 用户确认）：默认「全部账号合并流」，每行前缀 [账号·课程]；
           过滤下拉按账号收窄。单账号视图保留（点账号行 / 切回即可），
           LOG_LINES 分桶不动，合并流只是一个新渲染器。 -->
      <span class="log-tools">
        <select id="log-mode" onchange="setLogMode(this.value)"
                title="合并流 = 全部账号按时间混在一起，每行带账号前缀；单账号 = 选一个账号看它的日志">
          <option value="merged">全部账号（合并流）</option>
          <option value="single">单账号</option>
        </select>
        <!-- 账号多时下拉会很长（100 账号 = 101 项）→ 加一个即时过滤框。
             只做本地字符串过滤，不引入虚拟滚动（T7/T8 排到 >50 账号时）。 -->
        <input id="log-filter-q" type="search" placeholder="搜账号" autocomplete="off"
               oninput="renderLogFilter()" title="输入账号名/代号即时过滤下拉选项"
               style="width:84px;font-size:12px;padding:2px 6px;border:1px solid var(--line);border-radius:5px;background:var(--bg);color:var(--txt)">
        <select id="log-filter" onchange="setLogFilter(this.value)"
                title="选要看哪个账号的日志"></select>
      </span>
    </div>
    <div id="runlog"></div>
    <div class="ops-sub">操作记录</div>
    <div id="ops"></div>
  </section>
  </section>

  <!-- ------------------------------------------------ 视图 2：账号设置（整行全宽） -->
  <section id="view-account" class="pageview" role="tabpanel">

      <div class="card-head">
        <h2 id="acct-form-title">新增账号 <span class="muted" id="acct-form-meta"></span></h2>
        <div class="toolbar">
          <button type="button" class="mini" onclick="resetAccountForm()"
            title="清空表单，回到「新增账号」状态">清空</button>
        </div>
      </div>
      <form id="acct-form" onsubmit="return false">
        <div class="form-cols">
          <section class="fcard">
            <h3>基本信息</h3>
            <div class="fld">
            <label for="f-label">代号</label>
            <input id="f-label" type="text" placeholder="jia" autocomplete="off">
            <div class="hint">小写字母 / 数字 / _ / -，当文件名用</div>
          </div>
          <div class="fld">
            <label for="f-display">显示名</label>
            <input id="f-display" type="text" placeholder="甲同学" autocomplete="off">
            <div class="hint">只用于界面展示</div>
          </div>
          <div class="fld">
            <label for="f-seq">序号</label>
            <input id="f-seq" type="number" min="1" placeholder="自动生成">
            <div class="hint">自动生成，可改</div>
          </div>
          <div class="fld">
            <label for="f-school">学校</label>
            <input id="f-school" type="text" placeholder="示范学院" autocomplete="off">
            <div class="hint">非必填</div>
          </div>
          <div class="fld">
            <label for="f-major">专业</label>
            <input id="f-major" type="text" placeholder="计算机科学与技术" autocomplete="off">
            <div class="hint">非必填</div>
          </div>
          <div class="fld">
            <label for="f-grade">年级</label>
            <input id="f-grade" type="text" placeholder="2024 级" autocomplete="off">
            <div class="hint">非必填</div>
          </div>
          <div class="fld">
            <label for="f-student">学号</label>
            <input id="f-student" type="text" placeholder="2602220131" autocomplete="off">
            <div class="hint">非必填，只存本地</div>
          </div>
          </section>
          <section class="fcard">
            <h3>额度与端口</h3>
            <div class="fld">
            <label for="f-port">调试端口</label>
            <div class="row" style="gap:6px">
              <input id="f-port" type="number" min="1024" max="65535" placeholder="9222">
              <button class="mini" type="button" onclick="genPort()">随机</button>
            </div>
            <div class="hint">一账号一端口，点「随机」自动分配</div>
          </div>
          <div class="fld">
            <label for="f-sections">每日额度（节）</label>
            <input id="f-sections" type="number" min="0" max="40" placeholder="10">
            <div class="hint">0 = 不限；<b>按账号合计</b>，管<b>一天总共</b>能学几节<br>
              与表格里的「本次」框不同：那个只管<b>这一次</b>点「学习」跑几节</div>
          </div>
          <div class="fld">
            <label for="f-minutes">每日额度（分钟）</label>
            <input id="f-minutes" type="number" min="0" max="1440" placeholder="600">
            <div class="hint">0 = 不限；建议 ≥ 节数×60</div>
          </div>
          <div class="fld">
            <label for="f-enabled">启用</label>
            <span><input id="f-enabled" type="checkbox" checked> 参与调度</span>
            <div class="hint">停用后不参与调度，数据保留</div>
          </div>
          </section>
          <section class="fcard">
            <h3>登录凭据（只存本地，永不回显）</h3>
            <div class="fld">
            <label for="f-name">账号</label>
            <input id="f-name" type="text" autocomplete="off" placeholder="留空 = 不自动重登">
            <div class="hint" id="hint-name">留空 = 不写入 / 保持原样</div>
          </div>
          <div class="fld">
            <label for="f-pw">密码</label>
            <input id="f-pw" type="password" autocomplete="new-password" placeholder="留空 = 不改">
            <div class="hint">只存 data/accounts.local.json，永不回显</div>
          </div>
            <div class="fld" style="grid-template-columns:110px 1fr">
            <label>自定义</label>
            <div id="f-custom-box" class="custom-box"></div>
          </div>
          </section>
        </div>
        <div class="muted" id="dlg-err" style="color:var(--bad);margin-top:8px"></div>
        <div class="form-actions">
          <span class="sp"></span>
          <button type="button" onclick="resetAccountForm()">取消</button>
          <button class="primary" type="button" onclick="saveAccount()">保存</button>
        </div>
      </form>

      <!-- 面板设置（2026-11-03 用户问「panel.reload 配置项在页面哪里」→ 直接放页面上）
           ⚠ 用 section 而不是 .fcard：账号设置是**三栏**布局（.form-cols 里 3 张 fcard），
           多插一张 fcard 会破坏三栏结构（回归测试 test_three_cards 会红）。 -->
      <section style="margin-top:16px;padding:14px 16px;border:1px solid var(--line);
                      border-radius:12px;background:var(--card)">
        <h3 style="margin:0 0 8px">面板设置</h3>
        <div class="fld">
          <label for="f-reload">热重载</label>
          <span><input id="f-reload" type="checkbox" checked> 改代码后自动重启面板</span>
          <div class="hint">
            开着：改代码后面板自动重启、页面立刻最新，不用手动重启进程。<br>
            对挂机刷课<b>无影响</b>（刷课是独立子进程，面板重启不碰它）。<br>
            关掉：面板只在启动时读一次代码 —— 这正是 2026-11-03「改了代码页面却没变」的根因。
          </div>
        </div>
        <div class="fld">
          <label for="f-poll">刷新间隔</label>
          <span><input id="f-poll" type="number" min="1" max="60" step="1" value="4"> 秒</span>
          <div class="hint">面板每隔几秒拉一次数据（4 秒是默认值）。调大能省资源，调小更实时。</div>
        </div>
        <!-- 自动交卷开关（2026-12-09 用户要求）：只给课后练习用，正式考试永远人工 -->
        <div class="fld">
          <label for="f-autosubmit">自动交卷</label>
          <span><input id="f-autosubmit" type="checkbox"> 课后练习填完后自动交卷</span>
          <div class="hint">
            开启后，做练习时<b>4 项门禁全过</b>才自动交卷：<br>
            ① 来自节列表「做练习」入口（正式考试不走这条路）<br>
            ② 题库全覆盖（每题客观题 + 命中平台标准答案）<br>
            ③ 平台未答检查通过（调平台自己的判断）<br>
            ④ 二次验证无「不一致」<br>
            任一不过就停下，等你人工确认。<br>
            <b>保存后无需重启面板</b>，下次运行脚本即生效。
          </div>
        </div>
        <!-- 并发闸（P2a，2026-11-06）：同时跑几个账号的学习任务 -->
        <div class="fld">
          <label for="f-concurrency">同时学习上限</label>
          <span><input id="f-concurrency" type="number" min="1" max="20" step="1" value="2"> 个账号</span>
          <div class="hint">
            <b>全局</b>同时跑几个账号的学习任务（默认 <b>2</b>，可改 1~20）。<br>
            满了就不让再起，会提示「先停一个或调高上限」。<br>
            ⚠ 这不是「每天学几节」——那个是每个账号自己的日额度（见账号表）。<br>
            ⚠ 为什么不默认给大：本站并发面<b>还没验证过</b>；本机 10 个 Chrome 约 4~6GB 内存，
            且多账号同 IP 同时刷最容易被关联。想放开就自己调，出问题调回来即可。
          </div>
        </div>
        <div class="fld">
          <label for="f-jitter">启动错峰</label>
          <span><input id="f-jitter" type="number" min="0" max="120" step="1" value="30"> 秒</span>
          <div class="hint">
            批量启动时，每个账号开跑前<b>随机等 0~N 秒</b>（默认 30，0=不错峰）。<br>
            同一秒批量起好几个是"集群行为"最明显的形态，错开更像人。<br>
            只在<b>批量 ≥2 个</b>时生效；单个账号永远立即开跑。
          </div>
        </div>
        <div class="fld">
          <label for="f-perrun">每次跑几节</label>
          <span><input id="f-perrun" type="number" min="1" max="12" step="1" value="3"> 节</span>
          <div class="hint">
            点一次「学习」<b>这一次</b>最多跑几节（默认 <b>3</b>，可改 1~12）。<br>
            表格每行的「本次跑几节」输入框、批量「启动并学习」，<b>默认值都取这里</b>。<br>
            行内仍可临时改（只影响那一次），改这里则所有默认值跟着变。<br>
            ⚠ 与「账号日额度」不同：那个管<b>一天总共</b>（账号表里按账号设），
            这个管<b>这一次点下去</b>；两者取小，所以调大不会超刷。
          </div>
        </div>
        <div class="fld">
          <label for="f-fleet">全局日时长上限</label>
          <span><input id="f-fleet" type="number" min="0" max="1440" step="10" value="0"> 分钟</span>
          <div class="hint">
            <b>所有账号合计</b>一天最多学多久（默认 <b>0 = 不限</b>）。<br>
            与上面的「同时学习上限」是两回事：那个限<b>同时几个</b>，这个限<b>一天总共多少</b>。<br>
            也与账号表里的「每日时长」不同：那个是<b>每个账号各自</b>的额度，
            这个防的是「这台机器/这个出口 IP 一天总时长异常」。<br>
            ⚠ 开得太小会让前几个账号把配额吃光、后面的号一天都跑不了 —— 想用请按实际规模算。
          </div>
        </div>
        <div class="form-actions">
          <span class="sp"></span>
          <button type="button" onclick="savePanelSettings()">保存面板设置</button>
        </div>
      </section>
  </section>

  <!-- ------------------------------------------------ 视图 3：AI 模型（整行全宽） -->
  <section id="view-ai" class="pageview" role="tabpanel">

      <div class="card-head">
        <h2>AI 模型 <span class="muted" id="ai-meta"></span></h2>
        <div class="toolbar">
          <button class="primary" type="button" onclick="openProvider()"
            title="新增一个厂商：名字 + 接口地址 + 模型">＋ 新增厂商</button>
        </div>
      </div>
      <div id="ai"></div>
  </section>



  

</main>
<div id="toast"></div>

<!-- 新增厂商对话框：只填 name/base_url/model 三件套，Key 另有入口（页面里那个 password 框） -->
<dialog id="dlg-provider">
  <form method="dialog" onsubmit="return false">
    <div class="dlg-head">
      <b>新增厂商</b>
      <button class="mini" onclick="closeProvider()" type="button">关闭</button>
    </div>
    <div class="dlg-body">
      <div class="fld">
        <label for="pf-name">厂商名</label>
        <input id="pf-name" type="text" placeholder="我的接入" autocomplete="off">
        <div class="hint">只作展示；同名会覆盖老的</div>
      </div>
      <div class="fld">
        <label for="pf-url">接口地址</label>
        <input id="pf-url" type="text" placeholder="https://api.example.com/v1" autocomplete="off">
        <div class="hint">OpenAI 兼容地址，结尾不要带 /</div>
      </div>
      <div class="fld">
        <label for="pf-model">模型</label>
        <input id="pf-model" type="text" placeholder="my-model" autocomplete="off">
        <div class="hint">模型名，按厂商文档填</div>
      </div>
      <div class="dlg-err" id="pf-err"></div>
    </div>
    <div class="dlg-foot">
      <button type="button" onclick="closeProvider()">取消</button>
      <button class="primary" type="button" onclick="saveProvider()">保存</button>
    </div>
  </form>
</dialog>
<script>
let LABEL = "";
let COURSE = "";                 // 当前看哪门课的进度（"" = 后端默认那份）；2026-11-03
let BUSY = false;
let STATE = null;              // 最近一次 /api/state 的回包（编辑对话框回填用）

const el = (id) => document.getElementById(id);
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, c =>
  ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

function toast(msg, bad) {
  const d = document.createElement("div");
  d.className = "toast" + (bad ? " bad" : "");
  d.textContent = msg;
  el("toast").appendChild(d);
  setTimeout(() => d.remove(), bad ? 7000 : 4200);
}

// 全局持久提示条：长消息 / 带按钮的结果用它（toast 只停几秒，用户回来看就没了）。
// `html` 允许带按钮（如「启动浏览器并登录」），`bad` 决定左边框颜色。
function showNotice(html, bad) {
  const box = el("notice");
  if (!box) return;
  box.innerHTML = html || "";
  box.className = "b-notice" + (bad ? " bad" : "");
  box.hidden = !html;
}
function hideNotice() {
  const box = el("notice");
  if (box) { box.hidden = true; box.innerHTML = ""; }
}

async function post(url, body) {
  if (BUSY) return null;
  BUSY = true;
  try {
    const r = await fetch(url, { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify(Object.assign({ label: LABEL }, body || {})) });
    const data = await r.json();
    toast(data.message || data.error || (data.ok ? "已提交" : "失败"), !data.ok);
    return data;
  } catch (e) {
    toast("请求失败：" + e.message, true);
    return null;
  } finally {
    BUSY = false;
    load();
  }
}

function stateTag(row) {
  if (row.state === "done") return '<span class="tag t-done">已完成</span>';
  if (row.state === "learning") return '<span class="tag t-learn">学习中</span>';
  return '<span class="tag t-none">未学习</span>';
}

function practiceCell(row, withState) {
  // 「做过的」要看得出来（2026-11-24 用户：「如果做过的，在面板的列表中状态要发生修改」）。
  // 做过 1 次和做过 5 次对用户的决策完全不同（要不要重做、上次是不是做砸了）。
  const times = Number(row.attempt_count || 0);
  const lastAt = String(row.attempt_last_at || "");
  // 得分来自**平台判分页**（2026-12-08）：交卷后 `parse_review_online` 解析出的
  // `got_score` / `total_score`，由 `gxks_work._record_attempt_to_sections` 回写。
  // **不是本地推测** —— 用户明确要求「数据要和平台一致」。
  const gotScore = row.attempt_score;
  const maxScore = row.attempt_max_score;
  const hasScore = gotScore !== undefined && gotScore !== null && !!maxScore;

  // ⚠ 2026-12-09 改：标签文案从「已做 1 次 · 100/100 分」（约 170px）缩到
  //    「已做·100分」（约 60px）。**这是「已完成」列表水平滚动条的真凶之一** ——
  //    4 列内容合计约 610px，容器约 550px，溢出 60px。
  //
  // 为什么这么缩（四问见 devlog 2026-12-09-07）：
  //   · 次数比分数次要 → 次数进 title，分数留在标签上（用户 2026-12-09 选定）
  //   · 分母（总分）少见于不同题 → 也进 title，标签只留得分
  //   · 完整信息（做了几次 / 得分/满分 / 练习号 / 上次时间）全在 title，**信息不丢**
  //
  // 为什么不用「分两行显示」：会把行高撑高，历史上用户抱怨过「行距忽高忽低」；
  // 为什么不用「移到节名列后面」：节名列已锁 180px，塞进去要换行或撑宽，且语义混乱。
  let scoreTxt = "";
  if (hasScore) {
    const got = numv(gotScore);
    const max = numv(maxScore);
    // 整分时省略小数（100.0 -> 100），省几个字符
    scoreTxt = "·" + (Number.isInteger(got) ? got : got.toFixed(1)) + "分";
  }
  const didTitle = times
    ? "本账号已提交过 " + times + " 次"
      + (hasScore ? "；最近一次 " + numv(gotScore) + "/" + numv(maxScore) + " 分" : "")
      + (row.exam_id ? "；练习号 #" + row.exam_id : "")
      + (lastAt ? "；上次 " + lastAt : "")
    : "";
  const didTag = times
    ? '<span class="tag t-done" title="' + esc(didTitle) + '">已做' + scoreTxt + "</span>"
    : "";
  // ⚠ 2026-12-09 再压缩：原来固定拼「可重做/可做」标签 + 「#练习号」，
  // 两个元素合计约 110px，是练习列撑宽的另一半来源。
  // 现在：
  //   · 没做过 → 只留「可做」标签（要引导用户去做，需要看得见）
  //   · 做过了 → **不再拼「可重做」和「#id」**（信息全在 didTag 的 title 里），
  //     只留一个精简的「已做·100分」标签
  // ⚠ 2026-12-09 修：**「做练习」按钮原来在「操作」列里**，而我把已完成区的
  // 操作列删掉了 -> 按钮跟着消失，用户 2026-12-09 实拍「做练习按钮没有了，
  // 那我怎么做练习呢」。这是我自己引入的回归。
  //
  // 现在：已完成区（withState=false）**把按钮嵌进「练习」列**，
  // 待学区（withState=true）保持原样（按钮仍在「操作」列，那里还有「学这节」）。
  const workBtnHtml = row.practice_ready
    ? '<button class="mini primary" onclick="doWork(this)" data-id="' +
      esc(row.exam_id) + '" data-sec="' + esc(row.platform_chapter_id) +
      '" data-name="' + esc(row.name) + '">做练习</button>'
    : "";
  const tail = (!withState && workBtnHtml) ? " " + workBtnHtml : "";

  if (row.practice_ready) {
    if (times) return (didTag || '<span class="tag t-none">可重做</span>') + tail;
    return '<span class="tag t-bank" title="课后练习已解锁（练习号 #' +
      esc(row.exam_id) + '）">可做</span>' + tail;
  }
  // ⚠ 正在学的节：平台此时 `practice_locked=true`（要学完才解锁），
  // 直接写「未解锁」会和旁边的「学习中」并排成**自相矛盾**的观感
  // （2026-11-08 用户实拍截图：同一行「学习中 + 未解锁」）。
  // 这里改成「学完解锁」—— 语义准确（不是永久不可做），也不与「学习中」冲突。
  if (row.state === "learning") {
    return didTag + (didTag ? " " : "") +
      '<span class="tag t-low" title="正在学：平台要学完这一节才开放课后练习">' +
      "学完解锁</span>" + tail;
  }
  return didTag + (didTag ? " " : "") + '<span class="tag t-none">未解锁</span>' + tail;
}

// ---------------------------------------------------------------- 账号表格
// 为什么是表格：卡片每张 ~222px 高，20 个账号要 2300px；表格每行 ~44px，20 个约 1040px
// 且能在固定区里滚动。列对齐才能横向比较（谁的额度用完了、谁端口没开）。
//
// 选中集合记在 JS 里：4 秒轮询会整块重绘表格，状态不能只靠 DOM（与 SEC_OPEN 同理）。
const SEL = new Set();
const FILTER = { q: "", status: "", port: "", cred: "" };

function acctStatus(c) {
  if (!c.enabled) return "off";
  if (c.job) return "running";
  const t = c.today || {}, lim = c.limits || {};
  if (Number(lim.sections) > 0 && t.left_sections === 0) return "full";
  return "idle";
}

function acctStatusTag(c) {
  const s = acctStatus(c);
  if (s === "off") return '<span class="tag t-none">已停用</span>';
  if (s === "running") return '<span class="tag t-learn">运行中</span>';
  if (s === "full") return '<span class="tag t-low">额度用完</span>';
  // 空闲时再细分一层：浏览器没开 vs 开着待学（2026-11-07 用户「按钮多、分不清」）
  // 两者都能点「学习」，但"浏览器没开"会多一个 ⚡ 一键，状态先说出来更省心。
  if (!c.port_alive) return '<span class="tag t-none" title="浏览器没开：点行内 ⚡ 一键 会自动起浏览器再学">待启动</span>';
  return '<span class="tag t-done">空闲</span>';
}

// 搜索：名称/代号/端口/课程/序号/学校/专业/年级/学号/自定义字段 全都能搜
function acctSearchText(c, accRow) {
  const pf = (accRow && accRow.profile_fields) || {};
  const cf = (accRow && accRow.custom_fields) || {};
  return [c.label, c.display, c.port, c.course,
          pf.seq, pf.school, pf.major, pf.grade, pf.student_id,
          Object.keys(cf).join(" "), Object.values(cf).join(" ")]
    .map((v) => String(v === undefined || v === null ? "" : v)).join(" ").toLowerCase();
}

function visibleCards(state) {
  const cards = state.cards || [];
  const accounts = state.accounts || [];
  const q = (FILTER.q || "").trim().toLowerCase();
  return cards.filter((c) => {
    const accRow = accounts.find((a) => a.label === c.label) || null;
    if (q && acctSearchText(c, accRow).indexOf(q) < 0) return false;
    if (FILTER.status && acctStatus(c) !== FILTER.status) return false;
    if (FILTER.port === "alive" && !c.port_alive) return false;
    if (FILTER.port === "dead" && c.port_alive) return false;
    if (FILTER.cred === "yes" && !c.credentials) return false;
    if (FILTER.cred === "no" && c.credentials) return false;
    return true;
  });
}

function miniBar(done, total) {
  const pct = total > 0 ? Math.min(100, Math.round(done * 100 / total)) : 0;
  return '<span class="mini-bar"><i class="' + (pct >= 100 ? "" : "warn") +
    '" style="width:' + pct + '%"></i></span>';
}

// 搜索命中高亮：把文本里匹配 query 的片段包成 <mark>。
// 先 esc 再按转义后的串匹配——这样不会把用户的查询当成 HTML 注入。
// query 为空时原样返回（不做任何包裹，避免白加标签）。
function hl(text, query) {
  const s = String(text === undefined || text === null ? "" : text);
  const q = String(query || "").trim();
  if (!q) return esc(s);
  const low = s.toLowerCase(), ql = q.toLowerCase();
  let out = "", from = 0, at = low.indexOf(ql);
  while (at >= 0) {
    out += esc(s.slice(from, at)) + "<mark class=\"hit\">" +
      esc(s.slice(at, at + q.length)) + "</mark>";
    from = at + q.length;
    at = low.indexOf(ql, from);
  }
  return out + esc(s.slice(from));
}

// 一行 = 一个账号。学校/专业放名称下面那行小字（用户要的"一行+展开"里的静态摘要）。
function acctTr(c, accRow, cur) {
  const t = c.today || {}, lim = c.limits || {}, sec = c.sections || {};
  const snap = c.snapshot || {};
  const pf = (accRow && accRow.profile_fields) || {};
  const active = c.label === cur;
  const st = acctStatus(c);
  const secLim = Number(lim.sections) || 0;
  const left = t.left_sections === null || t.left_sections === undefined
    ? Infinity : Number(t.left_sections) || 0;
  let html = '<tr class="' + (active ? "cur " : "") + (c.enabled ? "" : "off") +
    '" data-label="' + esc(c.label) + '">';
  // ⚠ 运行中的账号**仍可勾选**（2026-11-06 用户问「已有账号在学，为何还能选」）：
  // 批量「停止」恰恰需要选中在跑的账号。所以不禁用，只在 title 里说清后果。
  html += '<td class="c-pick"><input type="checkbox" class="acct-pick"' +
    (SEL.has(c.label) ? " checked" : "") +
    (c.job ? ' title="该账号正在跑：批量「开始学习」会自动跳过它；批量「停止」用它"' : "") +
    ' data-label="' + esc(c.label) + '"></td>';
  html += '<td class="num muted">' + esc(pf.seq || "") + "</td>";
  // 搜索命中处高亮：用户搜"甲"时能直接看出这行为什么被筛出来
  const q = (FILTER.q || "").trim();
  const nameTxt = c.display || c.label;
  // 账号格子只放名字（用户 2026-11-02：「这些小字是否可以不要，会撑开列宽」）。
  // 端口/状态两列已删（与右侧「浏览器与会话」重复）；
  // 但「谁在跑」必须一眼看得出，所以用名字前的彩色圆点保留，不占列宽。
  // 复用函数开头已算好的 st（acctStatus(c)），不要重复声明
  const dotTitle = { running: "运行中", full: "额度用完", off: "已停用",
                     idle: "空闲" }[st] || st;
  html += '<td class="c-name"><span class="sdot ' + st + '" title="' + dotTitle +
    '"></span><b>' + hl(nameTxt, q) + "</b></td>";
  // 端口列强制单行（用户 2026-11-02：「端口里面的内容显示一行显示」）：
  // 端口号 + 活/停 标签本来在 66px 里会折成两行，现在列宽加到 84 且 nowrap。
  // 今日列：118px 里塞「12/10 节 ▮▮ + 480 分」会折行 → 分改成只有数字，
  // 单位「分」进 title（悬停可看全），保住单行。
  // 今日 = 「已完成 / 日上限 节」+ 迷你进度条 + 「今日分钟数 分」
  // 补上单位，避免只看到 0/10 ▬ 0 不知道是什么（用户 2026-11-02 问过）
  //
  // ⚠ 跨零点（2026-11-03）：夜里连播会跨零点，「今日」按墙钟日算会少算
  // 跨过去的那几节，用户看着别扭（实测 22:44 开跑学 3 节，显示「2 节」）。
  // ⇒ 主数字仍用**今日**（额度口径，必须准），旁边补一个「近24h」小字
  //    （⊇ 今日 → 显示更保守，绝不会让人多刷）。
  const r24 = c.recent24 || {};
  const r24s = Number(r24.sections) || 0;
  const tSec = Number(t.sections) || 0;
  const r24Extra = r24s > tSec ? r24s - tSec : 0;
  html += '<td class="c-today" title="今日已学 ' + esc(tSec) + " 节 / 上限 " +
    (secLim > 0 ? esc(secLim) + " 节" : "不限") + " · 共 " +
    esc(Math.round(Number(t.minutes) || 0)) + " 分钟" +
    (r24Extra ? "　·　近 24 小时共 " + esc(r24s) + " 节 / " +
      esc(Math.round(Number(r24.minutes) || 0)) + " 分钟（含跨零点前学的）" : "") + '">' +
    "<b>" + esc(tSec) + "</b>/" +
    (secLim > 0 ? esc(secLim) : "不限") + " 节" +
    miniBar(tSec, secLim > 0 ? secLim : Math.max(1, tSec || 1)) +
    '<span class="muted">' + esc(Math.round(Number(t.minutes) || 0)) + " 分</span>" +
    (r24Extra ? '<span class="c-r24" title="近 24 小时共 ' + esc(r24s) +
      ' 节（含跨零点前学的）">近24h ' + esc(r24s) + " 节</span>" : "") + "</td>";
  // G-11②（2026-11-08 用户拍板）：行内「在跑的迷你卡」。
  // 只在任务在跑且后端给了 running_section 时显示 —— 空闲账号不占视觉。
  // 格式：账号·课程·节名 + x/y 分 + 迷你条；节名过长用 CSS 省略，全称进 title。
  const rs = c.running_section;
  const mini = (c.job && rs && rs.name)
    ? '<span class="run-mini" title="' + esc(c.label) + ' · ' + esc(rs.course || "") +
        ' · ' + esc(rs.name) + ' · ' + esc(rs.done_minutes) + '/' +
        esc(rs.required_minutes) + ' 分">' +
        '<span class="run-mini-name">' + esc(rs.name) + "</span>" +
        '<span class="run-mini-num">' + esc(rs.done_minutes) + "/" +
        esc(rs.required_minutes) + " 分</span>" +
        miniBar(Number(rs.done_minutes) || 0,
                Math.max(1, Number(rs.required_minutes) || 1)) + "</span>"
    : "";
  // **课程进度列**（2026-11-08 用户：「7/8 节是有问题的吧，这个应该显示学了几节，
  // 总的有多少节吧」）。
  // 原来的 `done/total 节` 有歧义：`total` 是**这份缓存的行数**，缓存不全时
  // 就成了「7/8」—— 用户会读成「这门课只有 8 节」。现在分开写清：
  //   ① 有完整缓存（跑了「刷新节列表」）→ 「已学 34 节 / 共 36 节」；
  //   ② 缓存不全（只有刷课脚本经手过的节）→ 「已学 7 节 · 总数未知」+ ⚠ 提示，
  //      **绝不拿缓存行数冒充课程总节数**。
  const secDone = Number(sec.done) || 0;
  const secTotal = Number(sec.total) || 0;
  const secCell = secTotal
    ? (c.sections_partial
        ? '<span title="这份缓存只含刷课脚本经手过的节，不是课程全量。' +
          '点「刷新节列表」读完整列表后才知道总节数">已学 ' + esc(secDone) +
          ' 节 · 总数未知</span>'
        : '已学 ' + esc(secDone) + " 节 / 共 " + esc(secTotal) + " 节")
    : "—";
  html += '<td class="muted">' + secCell + mini + "</td>";
  // 登录列只留「快照时间」，把「无凭据」压成一个 ⚠ 图标（全称进 title）：
  // 92px 放不下「无快照 无凭据」两段文字，之前会把行高撑成两行。
  html += '<td class="muted">' + (snap.saved ? esc((snap.at || "").slice(5, 16))
    : "无快照") +
    (c.credentials ? ""
      : ' <span class="tag t-low" title="未配置账号密码：掉线即停，不能自动重登">⚠</span>') +
    "</td>";
  // 操作列：8 栏宽度下放不下 4 个全称按钮，改成「主按钮 + 图标按钮」，
  // 全称放 title 里（悬停可看）。删除仍用文字色区分危险操作。
  html += '<td class="c-ops">';
  if (c.job) {
    html += '<button class="mini danger" onclick="stopJob(\'' + esc(c.label) +
      '\')" title="停止这个账号的学习任务">停止</button>';
  } else if (!c.enabled) {
    html += '<button class="mini" disabled title="账号已停用；先点「启用」">停用中</button>';
  } else if (!c.port_alive) {
    html += '<button class="mini" disabled title="先点上方「启动浏览器」">未启动</button>';
  } else if (left <= 0) {
    html += '<button class="mini" disabled title="今日额度已用完（账本按账号统计）">额度满</button>';
  } else {
    // 「本次跑几节」可自己定（2026-11-04 用户要求）：
    // 原来写死 3，用户问「为什么不能设置」。日上限（daily_sections）管**一天总共**，
    // 这里管**这一次点下去跑几节** —— 两者取小（脚本侧 `run_gxks.py:181` 再兜一层），
    // 所以把这里调大也只是"最多跑到日上限"，不会超刷。
    const cap = left === Infinity ? 12 : Math.min(12, left);
    // ⚠ **记住用户填的值**（2026-11-04 用户实拍：「改了节数，点学习还是 3 节」）：
    // 账号表每 4 秒被 `load()` 整块重绘（`renderAccounts` 重建 innerHTML），
    // 输入框里的用户输入会被**重置回默认值** → 改了不起作用。
    // 用 `SEC_N` 记住每个账号填过的值，重绘时读回来。
    if (SEC_N.has(c.label)) {
      const saved = SEC_N.get(c.label);
      if (saved > cap) SEC_N.set(c.label, cap);          // 额度变了要收敛
    } else {
      // 初值来自面板设置（`sections_per_run`，默认 3）——用户问过「这个默认 3 会不会
      // 跟着设置项变」：现在会了（2026-11-07 统一）。仍是本账号的临时值，
      // 用户在手填后按 `SEC_N` 记住，不受 4 秒重绘影响。
      SEC_N.set(c.label, Math.min(perRunDefault(), cap));
    }
    const n = Math.min(Number(SEC_N.get(c.label)) || perRunDefault(), cap);
    // ⚠ 这个数字是「**本次**跑几节」，不是「每日额度」（2026-11-08 用户实拍：
    // 设了 4 却看到今日 5 节，以为超刷 —— 其实是「本次 4 节 + 早上 1 节 = 今日 5 节」）。
    // 两个数字都长成一个输入框，不加前缀极易混。前缀 + 口径写进 title。
    html += '<span class="sec-n-lab" title="本次点「学习」最多跑几节；' +
      '与「每日额度」无关——日额度在「✎ 编辑」里，管一天总共">本次</span>' +
      '<input class="sec-n" type="number" min="1" max="' + cap + '" value="' + n +
      '" data-label="' + esc(c.label) + '" title="本次跑几节（1~' + cap +
      '，日上限还剩 ' + (left === Infinity ? "不限" : left) + ' 节）" ' +
      'oninput="rememberSecN(this)" onchange="rememberSecN(this)">' +
      '<button class="mini primary" onclick="startStudyN(this)" data-label="' + esc(c.label) +
      '" title="按左边「本次」数字跑这一趟；中途可随时停止，学时保留。' +
      '每日总量受「每日额度」限制（在 ✎ 编辑里）">学习</button>' +
      // 浏览器没开时给一个「一键」：起浏览器→等就绪→开始学习（2026-11-06 用户要求）。
      // 浏览器已经开着就不显示 —— 那时「学习」本身就是一步到位，多一个按钮是噪音。
      (c.port_alive ? "" :
        '<button class="mini" onclick="startWithBrowser(this)" data-label="' + esc(c.label) +
        '" title="这个账号的浏览器没开：点这里自动起浏览器、等就绪、再开始学习">⚡ 一键</button>');
  }
  html += '<button class="mini" onclick="refreshSectionsFor(\'' + esc(c.label) + "','" +
    esc(c.course_value || "") + '\')" title="重读这门课的节列表（约 1 分钟）">↻</button>';
  html += '<button class="mini" onclick="openAccount(\'' + esc(c.label) +
    '\')" title="编辑：端口 / 日额度 / 学校 / 凭据">✎</button>';
  html += '<button class="mini" onclick="toggleAccount(\'' + esc(c.label) + "'," +
    (c.enabled ? "false" : "true") + ')" title="' +
    (c.enabled ? "停用（不参与调度）" : "重新启用") + '">' +
    (c.enabled ? "⊘" : "✓") + "</button>";
  html += '<button class="mini danger" onclick="deleteAccount(\'' + esc(c.label) +
    '\')" title="只删账号表里这一条，快照与 profile 保留">✕</button>';
  html += "</td></tr>";
  return html;
}

function renderBatchBar(shown) {
  const box = el("acct-batch");
  if (!box) return;
  // 统计（原来单独占表格上方一行，用户要求并进这一行）
  const tot = shown.reduce((a, c) => {
    const t = c.today || {};
    a.sections += Number(t.sections) || 0;
    a.minutes += Number(t.minutes) || 0;
    const r = c.recent24 || {};
    a.r24sections += Number(r.sections) || 0;
    const s = acctStatus(c);
    a[s] = (a[s] || 0) + 1;
    return a;
  }, { sections: 0, minutes: 0, r24sections: 0, off: 0, running: 0, full: 0, idle: 0 });

  let html = '<span class="tag t-ai" title="今日（按自然日，额度按它算）">合计 ' +
    tot.sections + " 节 · " + Math.round(tot.minutes) + " 分钟</span>" +
    (tot.r24sections > tot.sections
      ? '<span class="tag t-learn" title="近 24 小时（滑动窗口）：夜里连播跨零点时，' +
        '这一趟学的节数在这里">近24h ' + tot.r24sections + " 节</span>" : "") +
    '<span class="tag t-learn">运行中 ' + (tot.running || 0) + "</span>" +
    '<span class="tag t-none">空闲 ' + (tot.idle || 0) + "</span>" +
    (tot.full ? '<span class="tag t-low">额度用完 ' + tot.full + "</span>" : "") +
    (tot.off ? '<span class="tag t-none">停用 ' + tot.off + "</span>" : "");

  // 分隔符：统计与批量操作之间
  html += '<span class="bb-sep"></span>';

  const n = SEL.size;
  if (!n) {
    html += '<span class="muted">勾选左侧复选框可批量操作（' +
      shown.length + " 个账号可见）</span>";
    box.innerHTML = html;
    return;
  }
  // 选中的账号里有几个**正在跑**（2026-11-06 用户问「已有一号在学，为何还能勾」）：
  // 不能禁用复选框 —— 批量「停止」恰恰要选运行中的。改为在按钮上**提前说清**：
  // 「开始学习」会跳过它们，「停止」只会停它们。
  const picked = shown.filter((c) => SEL.has(c.label));
  const runningSel = picked.filter((c) => c.job).length;
  // 并发闸状态（P2a，2026-11-06）：让用户在**点之前**看到「上限几个、已经占了几个」，
  // 否则点了才被拒会莫名其妙。上限来自面板设置，跟着 /api/state 一起回来。
  const concLimit = Number((STATE && STATE.limit_concurrency) || 2) || 2;
  const concLive = Number((STATE && STATE.live_study) || 0) || 0;
  const room = Math.max(0, concLimit - concLive);
  // 全局日总量闸（P2b）：0 = 不限，只有真设了上限才显示这一项（否则是噪音）
  const fleetUsed = Number((STATE && STATE.fleet_minutes_today) || 0) || 0;
  const fleetLimit = Number((STATE && STATE.fleet_limit_minutes) || 0) || 0;
  const fleetFull = fleetLimit > 0 && fleetUsed >= fleetLimit;
  // 排队中的任务（P2b）：告诉用户"已经排上了，不用再点"
  const queuedRows = (STATE && STATE.queue) || [];
  const queueTag = queuedRows.length
    ? '<span class="tag t-ai" title="排队中：有账号跑完会自动开始' +
      (queuedRows.length ? "：" + esc(queuedRows.map((q) => q.label).join("、")) : "") +
      '">排队中 ' + queuedRows.length + "</span>"
    : "";
  const fleetTag = fleetLimit > 0
    ? '<span class="tag ' + (fleetFull ? "t-low" : "t-done") +
      '" title="今天所有账号合计已学 / 全局上限（在「面板设置」里改，0=不限）">今日合计 ' +
      Math.round(fleetUsed) + "/" + fleetLimit + " 分</span>"
    : "";
  const startTag = runningSel
    ? '开始学习<span class="bb-note">（跳过 ' + runningSel + " 个在跑）</span>"
    : "开始学习";
  // 「启动浏览器」只在**真的有几个浏览器没开**时才显示（2026-11-06 P1）：
  // 全都开着时这个按钮点了也没有意义，只会添乱。
  const deadSel = picked.filter((c) => !c.port_alive).length;
  const browserBtn = deadSel
    ? '<button class="mini" onclick="batchAction(\'start-browser\')" title="' +
      "为选中的账号逐个拉起 Chrome（每个约 10~40 秒，串行）；已在跑的自动跳过" +
      '">启动浏览器<span class="bb-note">（' + deadSel + " 个没开）</span></button>"
    : "";
  // P2（2026-11-07）：**一键启动并学习** —— 起浏览器 → 等就绪 → 直接开始学习。
  //
  // 用户问：「表格批量栏加『启动并学习』，那它和上面那行『启动浏览器』是否重复？」
  // 不重复，是**两个阶段**：
  //   「启动浏览器」= 只把 Chrome 拉起来 + 注入登录态，**不进学习**（适合先确认登录）；
  //   「启动并学习」= 拉起 + 等端口 + 直接开刷（适合"我就是要它开始跑"）。
  //   后者 = 前者 + `_study_one`，后端 `start-and-study` 早就有，这里只是把按钮补上。
  // 只在**有账号浏览器没开**时出现（都开着时它就是"开始学习"，没必要双份）。
  const studyBtn = deadSel
    ? '<button class="mini primary" onclick="batchAction(\'start-and-study\')" title="' +
      "一键：为没开浏览器的账号逐个拉起 Chrome（每个约 10~40 秒）→ 等端口就绪 → " +
      "自动开始学习。已在跑的自动跳过；并发满了的会排队" +
      // ⚠ 2026-11-29 用户实拍：「这个显示的也有问题，是不是应该显示已经正在运行的
      // 账号的状态或者运行的模式」。原来只说"要起几个浏览器"，没说"会启动几个学习任务"、
      // 也没说"跳过几个已在跑的"。补齐三项，用户点之前就能算清楚。
      '">启动并看视频<span class="bb-note">（起 ' + deadSel + " 个浏览器 · 启动 " +
      deadSel + " 个学习任务" +
      (runningSel ? " · 跳过 " + runningSel + " 个已在跑" : "") +
      "）</span></button>"
    : "";
  html += '<b>已选 ' + n + ' 个</b>' +
    (runningSel ? '<span class="tag t-learn">其中 ' + runningSel + " 个运行中</span>" : "") +
    // 并发状态：满了用红标签，没满用中性标签（用户一眼看出还能不能再起）
    '<span class="tag ' + (room > 0 ? "t-learn" : "t-low") +
    // ⚠ 2026-11-29 用户实拍：「为什么会显示并发 0/2，这不是并发」。
    // 它是**容量指示器**（同时学习上限 2、当前 0 个在跑），不是"你开了 2 个并发"。
    // 改成「同时学习 X/上限 Y」，语义明确。
    '" title="全局同时学习上限：现在 ' + concLive + ' 个在跑，最多允许 ' +
    concLimit + ' 个（在「账号设置 → 面板设置」里改）">同时学习 ' +
    concLive + "/上限 " + concLimit + "</span>" +
    fleetTag +
    queueTag +
    // 三个动作按「从轻到重」排：启动浏览器（只起）→ 启动并学习（起+学）→ 开始学习（只学）
    browserBtn +
    studyBtn +
    '<button class="mini' + (deadSel ? "" : " primary") + '" onclick="batchAction(\'start\')" title="' +
    (runningSel ? "已在跑的账号会自动跳过，只启动空闲的；不重复开" : "启动选中账号的学习任务")
    + (fleetFull ? "；⚠ 今日全局时长已满，点了会被拒"
       : (room > 0 ? "；本次最多再起 " + room + " 个（并发上限 " + concLimit + "）"
                   : "；并发已满，多出的会**排队**，有空位自动开始"))
    + '">' + startTag + "</button>" +
    '<button class="mini" onclick="batchAction(\'stop\')" title="' +
    (runningSel ? "停掉选中的运行中账号（没在跑的会跳过，不算失败）" : "停掉选中账号的学习任务")
    + '">停止</button>' +
    '<button class="mini" onclick="batchAction(\'enable\')">启用</button>' +
    '<button class="mini" onclick="batchAction(\'disable\')">停用</button>' +
    '<button class="mini danger" onclick="batchAction(\'delete\')">删除</button>' +
    '<button class="mini" onclick="clearSel()">取消选择</button>';
  box.innerHTML = html;
}

function renderAccounts(state) {
  const cards = state.cards || [];
  const accounts = state.accounts || [];
  const shown = visibleCards(state);
  el("accounts-meta").textContent = cards.length
    ? (shown.length === cards.length ? cards.length + " 个账号"
       : shown.length + " / " + cards.length + " 个账号")
    : "";
  renderBatchBar(shown);

  // 选中集合里已不存在的账号（被删了）要清掉，否则批量会带着幽灵代号去请求
  for (const lab of [...SEL]) {
    if (!cards.some((c) => c.label === lab)) SEL.delete(lab);
  }

  if (!cards.length) {
    el("accounts").innerHTML = '<div class="empty">还没有账号——点右上角「＋ 新增账号」，' +
      "或检查 data/accounts.local.json / data/account.local.json。</div>";
    return;
  }
  if (!shown.length) {
    el("accounts").innerHTML = '<div class="empty">没有符合筛选条件的账号——' +
      "点「清空」恢复全部。</div>";
    return;
  }

  // 多账号时给一行「合计」：单看每行无法回答"今天总共学了多少"
  const tot = shown.reduce((a, c) => {
    const t = c.today || {}, lim = c.limits || {};
    a.sections += Number(t.sections) || 0;
    a.minutes += Number(t.minutes) || 0;
    a[acctStatus(c)] = (a[acctStatus(c)] || 0) + 1;
    return a;
  }, { sections: 0, minutes: 0, off: 0, running: 0, full: 0, idle: 0 });
  const allChecked = shown.length > 0 && shown.every((c) => SEL.has(c.label));
  const rows = shown.map((c) => acctTr(
    c, accounts.find((a) => a.label === c.label) || null, state.label)).join("");
  // 列宽：账号列吃余量（min-width:0 + 省略号），其余各列给足不折行的最小宽度。
  // 2026-11-02 按实测预算收紧：固定列 530 → 456px，把省下的 74px 全给账号列。
  //   ☐28 / #30 / 端口 66 / 状态 76 / 今日 118 / 课程 66 / 登录 92 = 476
  let html = '<div class="table-wrap" style="max-height:none">' +
    '<table class="acct-tbl"><thead><tr>' +
    '<th class="c-pick"><input type="checkbox" id="acct-all"' +
    (allChecked ? " checked" : "") + ' title="全选当前可见"></th>' +
    '<th style="width:46px">序号</th>' +
    '<th style="width:18%">账号</th>' +
    '<th style="width:22%">今日</th>' +
    '<th style="width:11%">课程</th>' +
    '<th style="width:11%">登录</th>' +
    '<th style="width:26%">操作</th>' +
    "</tr></thead><tbody>" + rows + "</tbody></table></div>";
  if (!state.accounts_file) {
    html += '<div class="muted" style="margin-top:8px">当前是单账号回落' +
      "（data/account.local.json）。点「＋ 新增账号」会自动建 data/accounts.local.json，" +
      "一条账号一个 port / profile。</div>";
  }
  // 运行日志不再塞在这里（用户 2026-11-02：「黑色的刷课进程记录，
  // 要不要放在操作记录这块区域中单独一块」）→ 见 renderRunLog，
  // 已移到底部「日志记录」区，账号表保持干净。
  el("accounts").innerHTML = html;
}

// ---------------------------------------------------------------- 悬停详情
// 鼠标划到行上 → 浮层出现在行右侧（空间不够就放左侧）；移开自动隐藏。
// 浮层 `pointer-events:none`：它不拦鼠标，所以"移开行"一定触发 mouseout，不会卡住。
// 账号详情：**只显示列表里看不到的信息**（用户 2026-11-02：
// 「账号详情里面的内容如果在账号列表中有的就不需要显示」）。
// 列表已有 → 详情卡不再重复：显示名、端口、状态、今日 N/M 节、课程 done/total、快照时间。
// 这里只留列表装不下的：学校/专业/年级/学号、自定义字段、能否自动重登、正在跑。
// 账号详情：**只显示列表里看不到的信息**（用户 2026-11-02：
// 「在列表中有的，在这里面是否要显示……有些不要两个都显示」）。
// 格式（同日第二次要求）：`标签：值`，标签加粗+暗色，短字段两个一行。
function acctDetailHtml(c, accRow) {
  const pf = (accRow && accRow.profile_fields) || {};
  const cf = (accRow && accRow.custom_fields) || {};
  const has = (v) => v !== undefined && v !== null && String(v).trim() !== "";
  // 单元格：标签 + 值（CSS 用网格对齐，标签自带冒号）
  const cell = (k, v) => '<span class="dk">' + esc(k) + '</span>'
    + '<span class="dv">' + esc(v) + "</span>";
  const row = (k, v) => (has(v)
    ? '<div class="dgrid">' + cell(k, v) + "</div>" : "");
  let h = "";

  // ① 档案：长字段各占一行，年级/学号短、并成一行
  // 用户 2026-11-02：「学校与专业能放在一行吗，能尽量放一行的放一行」
  // → 学校+专业配对、年级+学号配对；太窄时 CSS 自动退回一行一个。
  let prof = "";
  if (has(pf.school) || has(pf.major)) {
    prof += '<div class="dgrid2">'
      + (has(pf.school) ? cell("学校", pf.school) : "")
      + (has(pf.major) ? cell("专业", pf.major) : "")
      + "</div>";
  }
  if (has(pf.grade) || has(pf.student_id)) {
    prof += '<div class="dgrid2">'
      + (has(pf.grade) ? cell("年级", pf.grade) : "")
      + (has(pf.student_id) ? cell("学号", pf.student_id) : "")
      + "</div>";
  }
  if (prof) h += '<div class="dsec">档案</div>' + prof;

  // ② 自定义字段：列表完全看不到
  const cfKeys = Object.keys(cf).filter((k) => has(cf[k]));
  if (cfKeys.length) {
    h += '<div class="dsec">自定义字段</div><div class="dgrid">'
      + cfKeys.map((k) => cell(k, cf[k])).join("") + "</div>";
  }

  // ③ 凭据与运行态：两个短项并一行
  h += '<div class="dsec">凭据与运行</div><div class="dgrid2">'
    + cell("自动重登", c.credentials ? "可以" : "不能（掉线即停）")
    + cell("正在跑", c.job ? (c.job.kind || "运行中") : "空闲")
    + "</div>";
  return h;
}

// 右列「账号详情」：**悬停预览 + 选中常驻**（用户 2026-11-02 两次要求合起来的效果）。
//   - 默认显示当前选中账号（state.label）
//   - 鼠标移到某一行 → 立刻换成那一行的详情（HOVER_LABEL）
//   - 移开 → 回到选中账号
// 与最初的浮层区别：位置固定在这一列，不再跟着鼠标飘、不遮挡表格。
let HOVER_LABEL = "";

function renderAcctSide(state, label) {
  const box = el("acct-detail");
  const meta = el("acct-side-meta");
  if (!box) return;
  const st = state || STATE || {};
  // 优先用显式传入的 label（悬停），否则用当前选中账号
  const want = String(label === undefined ? (st.label || "") : label);
  const c = ((st.cards) || []).find((x) => x.label === want) || null;
  if (!c) {
    box.innerHTML = '<div class="empty" style="padding:6px 0">还没有选中账号。</div>';
    if (meta) meta.textContent = "";
    return;
  }
  const accRow = ((st.accounts) || []).find((a) => a.label === want) || null;
  box.innerHTML = acctDetailHtml(c, accRow);
  // 悬停预览时标出来，避免用户误以为选中变了
  const isHover = want !== (st.label || "");
  if (meta) {
    meta.textContent = "· " + (c.display || c.label) + (isHover ? "（悬停预览）" : "");
  }
}

// 悬停某行 → 右侧详情跟着变；移开 → 回到选中账号
function hoverAcctSide(label) {
  HOVER_LABEL = label || "";
  renderAcctSide(STATE || {}, HOVER_LABEL);
  // 浏览器区也按账号区分（端口/profile/登录快照/会话检查都不同），
  // 所以悬停时一起切过去；移开回落到选中账号（用户 2026-11-02 明确问过这点）。
  renderBrowserFor(STATE || {}, HOVER_LABEL);
}

// 浏览器区**当前显示的是哪个账号**的浏览器（悬停预览时 = 被悬停的那个）。
//
// ⚠ 浏览器区那几个按钮必须用它，**不能用 `LABEL`**（2026-11-05 查出的真 bug）：
// `LABEL` 是「选中账号」，而悬停时右列会**切成被悬停账号**的信息
// （`hoverAcctSide` → `renderBrowserFor(state, HOVER_LABEL)`，端口/profile/
// 「面板启动」时间全变）。此时若按钮仍用 `LABEL`，就会出现
// **「看着 B 的浏览器，点下去停的是 A 的浏览器」** —— 操作错账号。
// 五个按钮（停止 / 启动并登录 / 检查 / 恢复登录 / 重新登录）全部受影响。
function browserLabel() {
  // ⚠ 2026-11-30 用户实拍：「我选择的是 TEST 账号，点击登录，
  //   怎么是把第一个账号林鑫阳登陆呢」。
  //
  // 根因：面板里有**两套「选择」**，用户以为是同一个东西：
  //   · 勾选（复选框，`SEL`）      → 只喂给**批量**操作
  //   · 当前选中（点账号行，`LABEL`）→ 单账号按钮（启动浏览器/检查/恢复…）用它
  // 用户在表格里勾了 `test`，但没点账号行，`LABEL` 还是 `default`
  // → 点「启动并登录」启动的是 9222（default），不是 9233（test）。
  // 操作记录实证：`2026-11-30 00:14:28 | default | browser-start | 端口 9222`。
  //
  // 修：**勾选了恰好 1 个账号时，优先用它** —— 这符合"我选了谁就操作谁"的直觉。
  // 勾 0 个 → 退回 `HOVER_LABEL || LABEL`（原行为，悬停预览仍正确）。
  // 勾 ≥2 个 → 也走原行为：多账号该走批量按钮，单账号按钮不该擅自挑一个。
  if (typeof SEL !== "undefined" && SEL && SEL.size === 1) {
    return [...SEL][0];
  }
  return HOVER_LABEL || LABEL;
}

// ---------------------------------------------------------------- 选择 / 筛选 / 批量
function syncSel() {
  const shown = visibleCards(STATE || {});
  renderBatchBar(shown);
  const all = el("acct-all");
  if (all) all.checked = shown.length > 0 && shown.every((c) => SEL.has(c.label));
}

function clearSel() {
  SEL.clear();
  load();
}

async function batchAction(action) {
  const labels = [...SEL];
  if (!labels.length) return;
  const CN = { start: "开始学习", stop: "停止", enable: "启用",
               disable: "停用", delete: "删除", "start-browser": "启动浏览器",
               "start-and-study": "启动并看视频" };
  // 选中里有几个正在跑。「开始学习」会跳过它们；「停用/删除」会被它们挡住
  // （后端拒绝：有任务在跑先停）—— 两种情况都要在**点之前**说清（2026-11-06）。
  const cards = (STATE && STATE.cards) || [];
  const runningSel = (action === "start" || action === "disable" || action === "delete")
    ? labels.filter((l) => {
        const c = cards.find((x) => x.label === l);
        return !!(c && c.job);
      })
    : [];
  if (action === "delete") {
    let msg = "删除选中的 " + labels.length + " 个账号？\n\n" +
      labels.join("、") + "\n\n只删账号表里这些条目；登录态快照与 profile 目录会保留。";
    if (runningSel.length) {
      msg += "\n\n其中 " + runningSel.length + " 个正在跑（" + runningSel.join("、") +
        "），会被拒绝 —— 要删它们请先「停止」。";
    }
    if (!confirm(msg)) return;
  } else if (action === "disable" && runningSel.length) {
    if (!confirm("对选中的 " + labels.length + " 个账号执行「停用」？\n\n" +
      "其中 " + runningSel.length + " 个正在跑（" + runningSel.join("、") +
      "），会被拒绝 —— 要停用它们请先「停止」。\n" +
      "其余 " + (labels.length - runningSel.length) + " 个会正常停用。")) {
      return;
    }
  } else if (action === "start" && runningSel.length) {
    // 已有账号在跑时要先把话说清：不会重复开，会跳过（2026-11-06 用户问过这点）
    if (!confirm("对选中的 " + labels.length + " 个账号执行「开始学习」？\n\n" +
      "其中 " + runningSel.length + " 个正在跑（" + runningSel.join("、") +
      "），会被自动跳过 —— 不会重复开同一个账号。\n" +
      "只启动剩下 " + (labels.length - runningSel.length) + " 个空闲的。")) {
      return;
    }
  } else if (action === "start-browser" || action === "start-and-study") {
    // 串行拉起 Chrome，每个冷启动 10~40 秒 —— 必须先告诉用户要等多久，
    // 否则会以为「点了没反应」而重复点（2026-11-06 P1）。
    const dead = labels.filter((l) => {
      const c = cards.find((x) => x.label === l);
      return !(c && c.port_alive);
    });
    const tail = action === "start-and-study"
      ? "完成后会自动注入登录态，**并直接开始学习**。"
      : "完成后会自动注入登录态（不会开始学习）。";
    if (!confirm((action === "start-and-study"
        ? "一键「启动并看视频」：对选中的 " + labels.length + " 个账号，"
        : "为选中的 " + labels.length + " 个账号启动浏览器？\n\n") +
      (action === "start-and-study" ? "\n\n" : "") +
      (dead.length ? dead.length + " 个的浏览器没开（" + dead.join("、") + "），会逐个拉起。\n"
        : "") +
      (labels.length - dead.length ? (labels.length - dead.length) + " 个已经在运行，会跳过。\n" : "") +
      "\n每个约 10~40 秒，**这段时间不要重复点**。" + tail)) {
      return;
    }
  } else if (!confirm("对选中的 " + labels.length + " 个账号执行「" +
      CN[action] + "」？")) {
    return;
  }
  const body = { labels: labels, action: action, confirm: true };
  // 「本次跑几节」的默认值统一来自面板设置（`sections_per_run`），不再各处写死 3。
  const perRun = Number((STATE && STATE.sections_per_run) || 3) || 3;
  if (action === "start" || action === "start-and-study") {
    // 批量也允许自己定（2026-11-04）：原来写死 3，与单账号行为不一致。
    const inp = prompt("本次每个账号跑几节？（1~12，默认 " + perRun + "）", String(perRun));
    if (inp === null) return;                       // 取消
    let n = parseInt(inp, 10);
    if (!Number.isFinite(n) || n < 1) n = perRun;
    if (n > 12) n = 12;
    body.max_sections = n;
  }
  const data = await (async () => {
    // 批量 N 个账号可能有 N 次端口探测，响应比单个慢得多；不设闸时连点会重复提交，
    // 第二次必然全「已在跑」→ 满屏跳过提示（2026-11-06）。
    if (BUSY) return null;
    BUSY = true;
    if (action === "start-browser" || action === "start-and-study") {
      // 串行起 Chrome 可能要好几分钟：必须让用户看到"正在做"，否则以为卡死
      toast((action === "start-and-study"
        ? "正在逐个起浏览器并开始学习（每个 10~40 秒，请勿重复点击）…"
        : "正在逐个启动浏览器（每个 10~40 秒，请勿重复点击）…"));
    }
    try {
      return await apiPost("/api/accounts/batch", body);
    } finally {
      BUSY = false;
    }
  })();
  if (!data) return;                                 // 上一批还没回来：忽略这次点击
  // 三类结果性质不同（2026-11-06）：
  //   跳过 = 本来就不需要做（已在跑 / 本来没在跑）→ 绿提示
  //   需先停止 = 状态前提不满足，用户能自己解决 → 黄提示（把原因说清）
  //   失败 = 真出错 → 红提示
  const realFail = Number(data.failed) || 0;
  const blockedN = Number(data.blocked) || 0;
  // 「浏览器没起」是最常见的真失败，且**用户能自己解决** → 用持久提示条
  // 把原文（端口号 + 启动命令）摊开，而不是 3 秒就消失的 toast。
  const noBrowser = (data.results || []).filter((r) => !r.ok && r.need_browser);
  if (noBrowser.length) {
    // 用后端给的 `label` 显示，不用 display：编号与账号表一致，方便对着找那一行
    showNotice("⚠ " + noBrowser.map((r) =>
      String(r.message || (r.label + " 启动失败"))).join("<br><br>").replace(/\n/g, "<br>"),
      true);
  } else if (blockedN) {
    // `blocked` 有三种来源，提示要分开说（2026-11-06 P2b）：
    //   有任务在跑（需先停）/ 全局日时长已满 —— 解法完全不同。
    const bl = (data.results || []).filter((r) => !r.ok && r.blocked);
    const byFleet = bl.filter((r) => r.fleet_full);
    const byBusy = bl.filter((r) => !r.fleet_full);
    const parts = [];
    if (byBusy.length) {
      parts.push("有 " + byBusy.length + " 个账号正在跑，需先「停止」再" + CN[action] +
        "：" + byBusy.map((r) => "「" + r.label + "」").join("、"));
    }
    if (byFleet.length) {
      parts.push(byFleet.length + " 个因「今日全局时长已满」未启动：" +
        byFleet.map((r) => "「" + r.label + "」").join("、") +
        " —— 到「面板设置」调高「全局日时长上限」或明天再跑");
    }
    showNotice("⚠ " + parts.join("<br><br>"), true);
  } else {
    // 排队不算失败：用绿 toast 说明"已排上，会自动开始"，别让用户以为要再点一次
    toast(data.message || data.error || "已提交", realFail > 0);
  }
  if (data.ok && action === "delete") SEL.clear();
  load();
}

function quickFilter(kind) {
  const s = el("acct-status"), p = el("acct-port"), c = el("acct-cred");
  if (s) s.value = ""; if (p) p.value = ""; if (c) c.value = "";
  if (kind === "running" && s) s.value = "running";
  else if (kind === "full" && s) s.value = "full";
  else if (kind === "dead" && p) p.value = "dead";
  else if (kind === "noconf" && c) c.value = "no";
  readFilter();
  load();
}

function clearFilter() {
  const q = el("acct-q");
  if (q) q.value = "";
  for (const id of ["acct-status", "acct-port", "acct-cred"]) {
    const e = el(id);
    if (e) e.value = "";
  }
  readFilter();
  load();
}

function readFilter() {
  FILTER.q = (el("acct-q") || {}).value || "";
  FILTER.status = (el("acct-status") || {}).value || "";
  FILTER.port = (el("acct-port") || {}).value || "";
  FILTER.cred = (el("acct-cred") || {}).value || "";
}


function pick(label) {
  if (!label || label === LABEL) return;
  LABEL = label;
  // 切换器由 renderAccountsSelect 刷新，这里不用手动改 select
  SEC_SIG = "";          // 换账号必须重建节进度（不同账号的签名可能撞车）
  load();
}

// 单账号「学习」：把「浏览器没起」这条**可照做**的提示摊开。
// `post()` 只弹通用 toast 看 message/error，端口号与启动命令会被截断/一闪而过。
// （2026-11-06 由 `startStudy` 改名扩写；原函数只发请求、失败只说一句泛化的话。）
async function startStudySafe(label, n) {
  // 与 `post()` 一样防连点：双击「学习」会起两个进程（后端虽会拦「已在跑」，
  // 但第二次必然报错弹红条，体验差）。BUSY 与 `post()` 共用同一把闸。
  if (BUSY) return;
  BUSY = true;
  let data = null;
  try {
    data = await apiPost("/api/study", { label: label, max_sections: n });
  } finally {
    BUSY = false;
  }
  if (data && data.ok) { toast(data.message || "已开始", false); load(); return; }
  if (data && data.need_browser) {
    showNotice("⚠ " + String(data.error || "").replace(/\n/g, "<br>"), true);
  } else {
    toast((data && (data.error || data.message)) || "没能启动", true);
  }
  load();
}

// 按行内输入框里的节数开始学习（2026-11-04）。
// 越界钳制在 1~12，且不超过该行 input 的 max（= 今日剩余额度）——
// 真正的额度兜底在脚本侧（`run_gxks.py:181` 取 min(本次, 剩余)），这里只是别让用户填错。
function startStudyN(btn) {
  const label = btn.dataset.label;
  const box = document.querySelector('.sec-n[data-label="' + label + '"]');
  const max = Math.max(1, parseInt((box && box.max) || "12", 10) || 12);
  let n = parseInt((box && box.value) || "3", 10);
  if (!Number.isFinite(n) || n < 1) n = 1;
  if (n > max) { n = max; if (box) box.value = String(max); }
  if (n > 12) n = 12;
  SEC_N.set(label, n);           // 记住这次的选择
  // 走 `startStudySafe`：浏览器没起时要把「端口 + 启动命令」摊开给人看，
  // 而不是弹一句一闪而过的「开始刷课」（2026-11-06）。
  startStudySafe(label, n);
}

// 一键：起浏览器 → 等端口就绪 → 开始学习（2026-11-06 用户要求）。
// 与上面那个「学习」按钮共用同一套节数读取，只是多了一步"先把浏览器弄起来"。
async function startWithBrowser(btn) {
  const label = btn.dataset.label;
  const box = document.querySelector('.sec-n[data-label="' + label + '"]');
  const max = Math.max(1, parseInt((box && box.max) || "12", 10) || 12);
  let n = parseInt((box && box.value) || "3", 10);
  if (!Number.isFinite(n) || n < 1) n = 1;
  if (n > max) n = max;
  if (n > 12) n = 12;
  if (BUSY) { toast("上一个操作还没完成，请稍等", true); return; }
  BUSY = true;
  hideNotice();
  toast("正在启动浏览器并注入登录态（约 10~40 秒），就绪后会自动开始学习…");
  let data = null;
  try {
    data = await apiPost("/api/study/start-with-browser",
                          { label: label, max_sections: n });
  } finally {
    BUSY = false;
  }
  if (data && data.ok) {
    toast(data.message || "已开始学习", false);
  } else if (data && data.need_browser) {
    showNotice("⚠ " + String(data.error || "").replace(/\n/g, "<br>"), true);
  } else {
    toast((data && (data.error || data.message)) || "没能启动", true);
  }
  load();
}

// 「本次跑几节」的**默认值**统一从面板设置读（`/api/state.sections_per_run`，默认 3）。
// 2026-11-07 之前这个 3 在页面里写死两处、后端写死两处，改一处其余不变（用户问过这点）。
function perRunDefault() {
  const n = Number((STATE && STATE.sections_per_run) || 3) || 3;
  return Math.max(1, Math.min(12, n));
}

// 记住「本次跑几节」的用户输入（2026-11-04）。
// ⚠ 必须记住：账号表每 4 秒整块重绘，输入框里的值会被重置回默认值 3。
const SEC_N = new Map();
function rememberSecN(box) {
  if (!box) return;
  const label = box.dataset.label;
  if (!label) return;
  let n = parseInt(box.value, 10);
  if (!Number.isFinite(n) || n < 1) n = 1;
  const max = parseInt(box.max || "12", 10) || 12;
  if (n > max) n = max;
  SEC_N.set(label, n);
}

function stopJob(label) {
  post("/api/stop", { label: label });
}

// ---------------------------------------------------------------- 账号管理
// 新增与修改共用同一张内嵌表单（原来是弹窗，用户 2026-10-31 要求并进 TAB）：
// `EDITING` 为空 = 新增，否则是被改的那个代号。
// 密码框永远不回填——面板拿不到密码（后端只回布尔），回填等于自欺。
let EDITING = "";

// 整页级 TAB 切换：账号与任务 / 账号设置 / AI 模型。
// 三个视图（#view-*）各自独占整行，切换只改 class；
// renderAi 只重画 #ai、renderAccounts 只重画 #accounts，都不碰 TAB 条，所以不会被轮询弹回。
const TABS = ["accounts", "account", "ai"];
function showTab(which) {
  const want = TABS.includes(which) ? which : "accounts";
  for (const t of TABS) {
    const btn = el("tab-btn-" + t), view = el("view-" + t);
    if (btn) {
      btn.classList.toggle("on", t === want);
      btn.setAttribute("aria-selected", t === want ? "true" : "false");
    }
    if (view) view.classList.toggle("on", t === want);
  }
  if (want === "ai") loadAi();          // 切到 AI 页时拉一次，保证看到最新
}

// 「＋ 新增账号」：切到账号 TAB 并清空表单
// 「＋ 新增账号」：清空表单 → 切到账号设置页 → 要一个随机端口 → 聚焦代号框
function newAccount() {
  EDITING = "";
  clearAccountFields();
  showTab("account");
  genPort();                    // 自动分配一个未占用端口，省得用户自己填
  const f = el("f-label");
  if (f) f.focus();
}

// 「取消 / 清空」：清空表单并**回到账号列表**（用户 2026-11-02：「取消功能也不能实现」）。
// 原来它调 openAccount("") —— 那只是把表单重置成新增态、人还停在表单页，
// 点完屏幕上几乎没变化，看起来就是"点了没反应"。
function resetAccountForm() {
  EDITING = "";
  clearAccountFields();
  showTab("accounts");
}

// 只清字段，不切页签（内部用）
function clearAccountFields() {
  el("dlg-err").textContent = "";
  el("f-label").value = "";
  el("f-label").disabled = false;
  el("f-display").value = "";
  el("f-seq").value = "";
  el("f-school").value = "";
  el("f-major").value = "";
  el("f-grade").value = "";
  el("f-student").value = "";
  el("f-port").value = "";
  el("f-sections").value = 10;
  el("f-minutes").value = 600;
  el("f-name").value = "";
  el("f-pw").value = "";
  el("f-enabled").checked = true;
  renderCustomFields({});
  const title = el("acct-form-title");
  if (title) title.textContent = "新增账号";
  const meta = el("acct-form-meta");
  if (meta) meta.textContent = "";
  const hint = el("hint-name");
  if (hint) hint.textContent = "留空 = 不自动重登，掉线即停（比乱试安全）";
}

function openAccount(label) {
  EDITING = label || "";
  const c = (STATE && (STATE.cards || []).find(x => x.label === label)) || null;
  // 从 /api/state 的 accounts 里取 profile_fields / custom_fields
  const accRow = (STATE && (STATE.accounts || []).find(x => x.label === label)) || null;
  const pf = (accRow && accRow.profile_fields) || {};
  const cf = (accRow && accRow.custom_fields) || {};
  const title = el("acct-form-title");
  if (title) {
    title.innerHTML = (label ? ("编辑账号 · " + esc(c ? (c.display || label) : label))
      : "新增账号") + ' <span class="muted" id="acct-form-meta"></span>';
  }
  const meta = el("acct-form-meta");
  if (meta) meta.textContent = label ? "（代号不可改）" : "（保存后出现在上方表格）";
  el("dlg-err").textContent = "";
  el("f-label").value = label || "";
  el("f-label").disabled = !!label;          // 改代号 = 重命名，会让登录态快照对不上，先不让改
  el("f-display").value = c ? (c.display || "") : "";
  el("f-seq").value = pf.seq || (label ? "" : "");
  el("f-school").value = pf.school || "";
  el("f-major").value = pf.major || "";
  el("f-grade").value = pf.grade || "";
  el("f-student").value = pf.student_id || "";
  el("f-port").value = c ? c.port : "";
  const lim = (c && c.limits) || {};
  // 用 `=== undefined` 判断而不是 `??`：`0`（不限）必须原样回填，不能被 `||` 吃掉
  el("f-sections").value = c ? (lim.sections === undefined ? 10 : lim.sections) : 10;
  el("f-minutes").value = c ? (lim.minutes === undefined ? 600 : lim.minutes) : 600;
  el("f-name").value = "";
  el("f-pw").value = "";
  el("f-enabled").checked = c ? !!c.enabled : true;
  el("hint-name").textContent = c && c.credentials
    ? "这个账号已有凭据；留空 = 保持原样（面板不回显密码）"
    : "留空 = 不自动重登，掉线即停（比乱试安全）";
  // 自定义字段：渲染成 key-value 行（可删）
  renderCustomFields(cf);
  if (!label) {
    // 新增时自动请求一个随机端口
    el("f-port").value = "";
    genPort();
  }
  showTab("account");
}

function renderCustomFields(cf) {
  const box = el("f-custom-box");
  if (!box) return;
  const keys = Object.keys(cf || {});
  let html = "";
  for (const k of keys) {
    html += '<div class="fld"><label>自定义</label>' +
      '<div class="row" style="gap:6px;flex:1">' +
      '<input type="text" class="cf-key" value="' + esc(k) + '" placeholder="字段名">' +
      '<input type="text" class="cf-val" value="' + esc(cf[k]) + '" placeholder="值">' +
      '<button class="mini danger" type="button" onclick="this.closest(\'.fld\').remove()">删</button>' +
      '</div></div>';
  }
  html += '<div class="fld"><label>自定义</label>' +
    '<div class="row" style="gap:6px;flex:1">' +
    '<input type="text" class="cf-key" placeholder="字段名">' +
    '<input type="text" class="cf-val" placeholder="值">' +
    '<button class="mini" type="button" onclick="addCustomRow()">加</button>' +
    '</div><div class="hint">随账号保存，不参与业务判定</div></div>';
  box.innerHTML = html;
}

function addCustomRow() {
  const box = el("f-custom-box");
  if (!box) return;
  const row = document.createElement("div");
  row.className = "fld";
  row.innerHTML = '<label>自定义</label>' +
    '<div class="row" style="gap:6px;flex:1">' +
    '<input type="text" class="cf-key" placeholder="字段名">' +
    '<input type="text" class="cf-val" placeholder="值">' +
    '<button class="mini danger" type="button" onclick="this.closest(\'.fld\').remove()">删</button>' +
    '</div>';
  box.appendChild(row);
}

async function genPort() {
  const r = await fetch("/api/accounts/next-port", { method: "POST" });
  const d = await r.json();
  if (d.ok) {
    el("f-port").value = d.port;
  } else {
    el("f-port").value = "";
  }
}

function closeAccount() {
  // 表单已内嵌进卡片，没有"关闭"这回事；保留函数名是为了不打断既有调用点，
  // 语义改成"清空并回到新增态"。
  resetAccountForm();
  EDITING = "";
}

// 统一读回包：后端 400 走 FastAPI 的 `{"detail": "..."}`，不是 `{"ok": false}`。
// 不处理的话前端会把失败当成功（`data.ok` 是 undefined → falsy → 显示“已提交”）。
async function apiPost(url, body) {
  const r = await fetch(url, {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body || {}),
  });
  let data = {};
  try { data = await r.json(); } catch (e) { data = {}; }
  if (!r.ok) {
    return { ok: false, error: data.detail || data.error || ("HTTP " + r.status) };
  }
  return data;
}

async function saveAccount() {
  const body = {
    label: el("f-label").value.trim().toLowerCase(),
    display: el("f-display").value.trim(),
    port: Number(el("f-port").value),
    daily_sections: Number(el("f-sections").value),
    daily_minutes: Number(el("f-minutes").value),
    enabled: el("f-enabled").checked,
    // 预置描述字段（全部非必填，只作展示/筛选）
    seq: el("f-seq").value.trim() ? Number(el("f-seq").value) : undefined,
    school: el("f-school").value.trim(),
    major: el("f-major").value.trim(),
    grade: el("f-grade").value.trim(),
    student_id: el("f-student").value.trim(),
  };
  if (EDITING) body.original_label = EDITING;
  const name = el("f-name").value.trim();
  const pw = el("f-pw").value;
  if (name) body.name = name;                // 空 = 不改（后端只认显式给值）
  if (pw) body.pw = pw;
  // 自定义字段：收集所有 cf-key / cf-val 对
  const custom = {};
  document.querySelectorAll("#f-custom-box .cf-key").forEach((k) => {
    const key = k.value.trim();
    if (key) {
      const v = k.parentElement.querySelector(".cf-val");
      custom[key] = v ? v.value : "";
    }
  });
  if (Object.keys(custom).length) body.custom = custom;
  if (!body.label) { el("dlg-err").textContent = "代号不能为空"; return; }
  // 空输入框 `Number("")` 是 0，会被当成“不限”悄悄存进去 —— 必须当成非法
  for (const [id, cn] of [["f-port", "端口"], ["f-sections", "日节数上限"],
                          ["f-minutes", "日时长上限"]]) {
    if (el(id).value.trim() === "") {
      el("dlg-err").textContent = cn + "不能为空（要“不限”请显式填 0）";
      return;
    }
  }
  for (const [key, cn] of [["port", "端口"], ["daily_sections", "日节数上限"],
                           ["daily_minutes", "日时长上限"]]) {
    if (!Number.isFinite(body[key])) {
      el("dlg-err").textContent = cn + "必须是数字";
      return;
    }
  }
  el("dlg-err").textContent = "";
  const data = await apiPost("/api/accounts/save", body);
  if (!data.ok) { el("dlg-err").textContent = data.error || "保存失败"; return; }
  const wasNew = !EDITING;                   // closeAccount 会清空 EDITING，先记下来
  closeAccount();
  toast(data.message || "已保存");
  if (wasNew && data.account) LABEL = data.account.label;
  load();
}

// 统一读回包：后端 400 走 FastAPI 的 `{"detail": "..."}`，不是 `{"ok": false}`。
// 不处理的话前端会把失败当成功（`data.ok` 是 undefined → falsy → 显示“已提交”）。
async function toggleAccount(label, enabled) {
  const data = await apiPost("/api/accounts/toggle",
    { label: label, enabled: enabled });
  toast(data.message || data.error || "已提交", !data.ok);
  load();
}

async function deleteAccount(label) {
  if (!confirm("删除账号「" + label + "」？\n\n只删账号表里这一条；"
    + "登录态快照与 profile 目录会保留在磁盘上。")) return;
  const data = await apiPost("/api/accounts/delete", { label: label, confirm: true });
  toast(data.message || data.error || "已提交", !data.ok);
  load();
}

// 复制该账号的 Chrome 启动命令（用户 2026-11-02：面板在非交互会话里
// 无法启动 GUI 程序 —— Python 里 Popen 会被沙箱终止、经 PowerShell 也不行。
// 所以给一个一键复制的命令行，用户在自己的 PowerShell 窗口粘一下即可。）
async function copyChromeCmd() {
  const b = (STATE && STATE.browser) || {};
  const chrome = b.chrome || "chrome.exe";
  const port = b.port || "";
  const profile = b.profile || "";
  if (!port || !profile) {
    toast("还没拿到端口 / profile，稍等刷新后再试", true);
    return;
  }
  const cmd = '"' + chrome + '" --remote-debugging-port=' + port
    + ' --user-data-dir="' + profile + '"'
    + " --no-first-run --no-default-browser-check --no-proxy-server";
  try {
    await navigator.clipboard.writeText(cmd);
    toast("已复制启动命令，粘到你的 PowerShell 窗口执行即可");
  } catch (e) {
    // 非 https / 无剪贴板权限时退化为弹窗手动复制
    window.prompt("复制下面这条命令到 PowerShell 执行：", cmd);
  }
}

// 按**指定账号**渲染浏览器区（悬停预览用）；不传 label 就用当前选中账号。
// 数据来源：state.browsers[label]（后端一次算全），没有就退回 state.browser。
function renderBrowserFor(state, label) {
  const want = String(label === undefined ? "" : label) || (state && state.label) || "";
  const all = (state && state.browsers) || {};
  const b = all[want] || (want === (state && state.label) ? (state && state.browser) : null);
  renderBrowser(state, b, want);
}

function renderBrowser(state, browser, label) {
  const b = browser || (state && state.browser) || {};
  const who = String(label || (state && state.label) || "");
  const s = b.session || null;
  const managed = b.backend === "managed";
  // 这段数据是**按账号**的（端口 / profile 目录 / 登录态快照 / 会话检查结果都按 label 取），
  // 所以标题上要写清是谁的浏览器，否则切账号时数字变了用户不知道看的是谁（2026-11-02）。
  const card = ((state && state.cards) || []).find((x) => x.label === who) || null;
  el("browser-meta").textContent = card
    ? "· " + (card.display || card.label) + "（端口 " + (b.port || "?") + "）"
    : "";
  // 三枚标签排一行（用户 2026-11-02 截图要求），见 .b-tags
  // + 交互式计划任务状态（2026-11-23 方案 B）：每账号一个任务，
  // 未注册时会自动注册，但**注册失败**是「启动不了浏览器」的常见原因，
  // 所以必须让用户一眼能看到，而不是等点了按钮才报错。
  const task = (state && state.chrome_task) || null;
  let html = '<div class="b-tags">' +
    '<span class="tag ' + (managed ? "t-ai" : "t-bank") + '">' +
    (managed ? "managed · 程序自起（容器形态）" : "cdp · 连你已开的 Chrome") + "</span>" +
    '<span class="tag ' + (b.port_alive ? "t-done" : "t-none") + '">端口 ' +
    esc(b.port) + (b.port_alive ? " 活着" : " 未监听") + "</span>" +
    (b.started_by_panel ? '<span class="tag t-learn">面板启动 · ' + esc(b.since) + "</span>" : "") +
    (task
      ? '<span class="tag ' + (task.registered ? "t-done" : "t-low") +
        '" title="交互式计划任务：' + esc(task.name || "") +
        '（每个账号一个，首次使用时自动注册）">任务' +
        (task.registered ? " 已注册" : " 未注册") + "</span>"
      : "") +
    "</div>";
  // 登录状态写到「会话」行末尾的占位里（用户 2026-11-02：「可以把已登录放在这一行」）
  //
  // ⚠ **只有浏览器活着时才算数**（2026-11-07 用户实拍抓到的 bug）：
  // `session_<label>.json` 是**上一次检查的结果**，可能是昨天写的。浏览器关掉后
  // 它还写着 `logged_in: true`，于是界面一直亮着绿「已登录」，让人以为已经登好了
  // —— 实际上那个 Chrome 根本没有进程、cookie 也早随浏览器消失（本站 cookie 全是会话级）。
  // 判据改成：`port_alive && session.logged_in` 才是「已登录」；否则一律「未运行」。
  const loginBox = el("b-login");
  if (loginBox) {
    if (!b.port_alive) {
      // 浏览器没开：不管上次检查结果如何，当前都谈不上"已登录"
      loginBox.innerHTML = s
        ? '<span class="tag t-none" title="浏览器没开（端口 ' + esc(b.port) +
          ' 未监听）。上次检查是 ' + esc(s.checked_at || "?") +
          ' 的结果，现在不适用">未运行</span>'
        : '<span class="tag t-none" title="浏览器没开">未运行</span>';
    } else {
      loginBox.innerHTML = s
        ? '<span class="tag ' + (s.logged_in ? "t-done" : "t-low") + '">' +
          (s.logged_in ? "已登录" : "未登录") + "</span>"
        : '<span class="tag t-none" title="浏览器开着，但还没点过「检查」">未检查</span>';
    }
  }
  // 紧凑双列：原来 6 行竖表占了整张卡，右边一长条空白。
  // 现在短项并排（Chrome / profile / 凭据），长项（快照、上次检查）独占一行。
  // 「账号密码」改为浏览器行的标签（见下面写 b-cred 占位）；
  // 这里只剩路径等长项，不再有并排短项。
  const credBox = el("b-cred");
  if (credBox) {
    credBox.innerHTML = '<span class="tag ' +
      (b.credentials ? "t-done" : "t-low") + '" title="' +
      (b.credentials ? "已配账号密码：掉线可自动重登" : "未配账号密码：掉线即停") +
      '">' + (b.credentials ? "已配密码" : "无密码") + "</span>";
  }
  // 长项：各自一行，但值截断 + title 看全文（避免把卡撑高）
  const long = [];
  if (b.state && b.state.saved) {
    long.push(["登录态快照", esc(b.state.at) + " · " + esc(b.state.cookies) + " 条" +
      (b.state.session_level && b.state.session_level.length ? "（会话级）" : "")]);
  } else {
    long.push(["登录态快照", "未存（先点「检查会话」）"]);
  }
  // 「上次检查」必须标明**它是过去时**（2026-11-07）：浏览器没开时加一句提示，
  // 否则用户会拿昨天的"已登录"当成现在，点「学习」才发现要重登。
  long.push(["上次检查", s
    ? esc(s.checked_at) + " · " + (s.logged_in ? "已登录" : "未登录") +
      (s.navigated ? "（导航了）" : "（零请求）") +
      (b.port_alive ? "" : " · 浏览器已关，此结果不适用")
    : "没查过"]);
  if (managed) {
    long.push(["managed", b.managed_profile ? "profile 已建" : "profile 未建（首跑 = 未登录）"]);
  }
  // 路径类：整行 + 允许换行，不再被 ellipsis 截断
  const paths = [
    ["Chrome", b.chrome_ok ? esc(b.chrome) : "没找到（设 XXT_GXKS_CHROME）"],
    ["profile", b.profile ? esc(b.profile) + (b.profile_set ? "" : "（默认）") : "—"],
  ];
  for (const [k, v] of paths) {
    html += '<div class="bi-line path"><span class="k">' + esc(k) + '</span>' +
      '<span class="v" title="' + v + '">' + v + "</span></div>";
  }
  for (const [k, v] of long) {
    html += '<div class="bi-line"><span class="k">' + esc(k) + '</span>' +
      '<span class="v" title="' + v + '">' + v + "</span></div>";
  }
  if (managed) {
    html += '<div class="muted" style="margin-top:8px;line-height:1.5">managed 后端不靠外部 Chrome：' +
      "浏览器由脚本自己起。要人工看窗口/点交卷，请把 config/settings.local.toml 的 " +
      "browser_backend 改回 cdp。</div>";
  }
  el("browser").innerHTML = html;
  el("browser-meta").textContent = b.can_start ? "" : (managed ? "" : "缺 Chrome，启动按钮不可用");
  // ------------------------------------------------------------------ P3（2026-11-07）
  // 「为什么这个按钮点不动」必须**写在按钮上**，不能只藏在 title 里。
  //
  // 用户实拍反馈：「启动并登录这个按钮还是高亮可点击的」——
  // 原来浏览器已在跑时按钮只是变灰，原因要靠悬停 title 才看得到；
  // 而端口没开、却还显示「已登录」（昨天那次检查结果）时，更让人以为已经搞定。
  //
  // 做法：按钮文案随状态变，并把原因写进 title：
  //   端口活着 → 「已运行」+ 灰；缺 Chrome → 「缺 Chrome」；否则「启动并登录」。
  //
  // ⚠ 2026-11-24：**文案与 title 必须同时考虑勾选数**。
  // 用户实拍：「勾选第 2 个账号时右边按钮会变成启动 2 个，过一会儿又变成原来的、
  // 一会儿又变回来」——因为 `hoverAcctSide()`（鼠标划过账号行）也会调本函数，
  // 而这里原来无条件写「启动并登录」；4 秒轮询末尾的 `renderBrowserBatch()`
  // 又写「启动 N 个」→ 两个来源来回覆盖，按钮就闪。
  // 现在两个函数用同一套判定（`startBtnLabel()`），谁后执行都不会打架。
  const startBtn = el("btn-bstart");
  if (startBtn) {
    startBtn.disabled = !!b.port_alive || !b.can_start;
    const picked = SEL.size;
    // 勾选里「端口没开」= 真正需要启动的；「端口已开」= 会跳过的。
    // ⚠ 2026-11-29：之前直接用 picked 当"启动几个"，把已运行的也算进去了（用户实拍）。
    const selCards = ((STATE && STATE.cards) || []).filter((c) => SEL.has(c.label));
    const deadCount = selCards.filter((c) => !c.port_alive).length;
    const skippedCount = picked - deadCount;
    if (!b.can_start) {
      startBtn.textContent = "缺 Chrome";
      startBtn.title = "没找到 Chrome：设环境变量 XXT_GXKS_CHROME 指向 chrome.exe";
    } else if (b.port_alive) {
      startBtn.textContent = "已运行";
      startBtn.title = "端口 " + b.port + " 已经在监听 = 这个账号的浏览器开着，" +
        "不需要再启动。要重启请先点右边「停止」。";
    } else if (picked >= 2) {
      // 勾了多个：这个按钮是多账号入口（`startBrowser()` 会转批量）
      //
      // ⚠ 2026-11-29 用户实拍：「我现在只选择 1 个，先前启动过的那个还是算在内了，
      //   重复算了」。原来这里用 `picked`（**勾选数**）显示，勾了 test（已在跑）
      //   + default（没开）就显示「启动 2 个」，而实际只需要启动 1 个。
      //   改用 `deadCount`（勾选里**端口没开**的数量）—— 与批量栏的 `deadSel` 同口径。
      startBtn.textContent = deadCount
        ? "启动 " + deadCount + " 个" +
          (skippedCount ? "（跳过 " + skippedCount + " 个已运行）" : "")
        : "都已在运行";
      startBtn.title = "勾选了 " + picked + " 个账号，其中 " +
        (skippedCount ? skippedCount + " 个已在运行（会跳过）、" : "") +
        deadCount + " 个需要启动 Chrome（各自注入登录态）";
    } else {
      // ⚠ 2026-11-30 方案 B：单账号时**按钮上直接写清账号名与端口**。
      //
      // 用户实拍：「我选择的是 TEST 账号，点击登录，怎么是把第一个账号林鑫阳登陆呢」。
      // 根因见 `browserLabel()` 的注释（勾选 ≠ 选中）。修了那处之后，
      // 这里再把「到底操作谁」写在按钮上，避免任何歧义：
      //   原来是「启动并登录」→ 看不出是哪个账号
      //   现在「启动 test（9233）」→ 一眼确认
      //
      // 只在**勾选了 1 个账号**时带名字（此时 browserLabel() 会返回它）；
      // 其它情况保持原文案，避免按钮过长（2026-11-06 定过批量行不能换行）。
      const oneSel = SEL.size === 1 ? [...SEL][0] : "";
      const onePort = (oneSel
        ? ((selCards[0] || {}).port || "")
        : (b.port || ""));
      const oneName = oneSel || who || "";
      if (oneName) {
        startBtn.textContent = "启动 " + oneName;
        startBtn.title = "将为账号「" + oneName + "」拉起 Chrome（端口 " +
          (onePort || "?") + "），并自动注入登录态快照。" +
          (oneSel ? "（来自表格里的勾选）" : "");
      } else {
        startBtn.textContent = "启动并登录";
      }
      startBtn.title = startBtn.title || (
        "用本账号的端口与 profile 目录拉起 Chrome，" +
        "并自动注入登录态快照（一键可用）。勾选 2 个以上账号时这里会自动变成批量");
    }
  }
  el("btn-bstop").disabled = !b.started_by_panel;
  // 恢复/重登必须先有活着的浏览器（注入与填表都得占着那个页面）
  el("btn-srestore").disabled = !b.port_alive || !(b.state && b.state.saved);
  el("btn-rlogin").disabled = !b.port_alive || !b.credentials;
}

// ---------------------------------------------------------------- AI 模型配置
// 厂商列表可增删改；每个配置项都把后端给的说明渲染出来（用户要求"做好对应每个配置项的说明"）。
// ⚠ Key **只提交、不回显**：界面只显示"已配置 / 未配置"，输入框留空表示不修改。
function openProvider() {
  el("dlg-provider").showModal();
  el("pf-name").value = "";
  el("pf-url").value = "";
  el("pf-model").value = "";
  el("pf-err").textContent = "";
}
function closeProvider() { el("dlg-provider").close(); }
async function saveProvider() {
  const name = el("pf-name").value.trim();
  const base_url = el("pf-url").value.trim();
  const model = el("pf-model").value.trim();
  const data = await apiPost("/api/ai/provider",
    { name: name, base_url: base_url, model: model });
  if (!data.ok) {
    el("pf-err").textContent = data.error || "保存失败";
    return;
  }
  closeProvider();
  toast(data.message || "已保存");
  load();
}

function renderAi(state) {
  const a = state.ai || null;
  const box = el("ai");
  if (!a) {
    box.innerHTML = '<div class="empty">AI 配置还没有加载。</div>';
    return;
  }
  const cur = a.current || {};
  const hasKey = !!cur.has_key;
  el("ai-meta").textContent = cur.name
    ? "当前：" + cur.name + (cur.model ? " · " + cur.model : "") +
      (hasKey ? "" : "（未配 Key）")
    : "";

  // 布局（2026-11-02 重做）：左栏 = 厂商与参数，右栏 = 该厂商的 Key + 测试。
  // Key 按厂商分开存，所以右栏标题要写明是哪家的。
  let html = '<div class="ai-wrap">';

  // ---------- 左栏：厂商 + 参数
  html += '<div class="ai-panel">';
  html += '<div class="ai-ptitle">厂商与参数</div>';

  html += '<div class="ai-row">';
  html += '<span class="ai-lab">厂商</span>';
  html += '<select id="ai-provider" title="选一个厂商；名字后面带 ● 表示它已配 Key">';
  for (const p2 of a.providers || []) {
    const sel = (p2.name === cur.name) ? " selected" : "";
    html += '<option value="' + esc(p2.name) + '"' + sel + '>' +
      esc(p2.name) + (p2.has_key ? " ●" : "") + "</option>";
  }
  html += "</select>";
  html += '<button class="mini primary" type="button" onclick="applyProvider()"'
    + ' title="把选中的厂商设为当前使用">应用</button>';
  html += '<button class="mini danger" type="button" onclick="delProvider()"'
    + ' title="删除当前厂商及其 Key（内置的删不掉，只会回落到默认）">删除</button>';
  html += "</div>";

  // 参数：接口地址 / 模型（带拉取）/ 超时
  html += '<div class="ai-grid">';
  html += aiField(a, "base_url", "接口地址", cur.base_url || "", "text");
  // 模型：输入框 + 「拉取」按钮（从厂商 /models 取）
  const mf = (a.fields || []).find((x) => x.key === "model");
  html += '<div class="ai-f">'
    + '<label class="ai-lab" for="ai-model">模型</label>'
    + '<div class="ai-inline">'
    + '<input id="ai-model" type="text" list="ai-models-dl" value="'
    + esc(cur.model || "") + '" placeholder="模型名">'
    + '<button class="mini" type="button" onclick="fetchModels()"'
    + ' title="从该厂商的 /models 接口拉取可用模型">拉取</button>'
    + '</div>'
    + '<datalist id="ai-models-dl"></datalist>'
    + '<div class="ai-hint">' + esc(mf ? mf.desc : "") + "</div></div>";
  html += aiField(a, "timeout", "超时（秒）", String(a.timeout || 60), "number");
  html += "</div>";
  html += "</div>";

  // ---------- 右栏：该厂商的 Key + 测试
  html += '<div class="ai-panel ai-panel-key">';
  html += '<div class="ai-ptitle">API Key'
    + '<span class="tag ' + (hasKey ? "t-done" : "t-low") + '">'
    + (hasKey ? "已配置" : "未配置") + "</span></div>";
  html += '<div class="ai-hint" style="margin:0 0 6px">当前厂商：<b>'
    + esc(cur.name || "") + "</b>（每家的 Key 分开保存，切换不用重填）</div>";
  html += '<input id="ai-key" type="password" autocomplete="new-password"'
    + ' placeholder="' + (hasKey ? "已配置（留空 = 不改）" : "粘贴 Key") + '">';
  html += '<div class="ai-btns">'
    + '<button class="mini primary" type="button" onclick="saveKey()"'
    + ' title="加密保存到本机 data/ 下的库，只属于当前厂商">保存 Key</button>'
    + (hasKey ? '<button class="mini danger" type="button" onclick="clearKey()"'
        + ' title="删掉当前厂商的 Key">清除</button>' : "")
    + "</div>";
  html += '<div class="ai-hint" style="margin-top:6px">'
    + "加密存本机 data/ 下的库，不入库、不回显。" + "</div>";
  if (a.legacy_key) {
    html += '<div class="ai-hint" style="margin-top:6px">'
      + "当前用的是旧版全局 Key；保存一次本厂商的 Key 后会改为按厂商存。</div>";
  }

  // 测试连通
  html += '<div class="ai-test">';
  html += '<button class="mini primary" type="button" onclick="testAi()"'
    + ' style="width:100%" title="真发一次最小对话，验证地址+Key+模型">测试连通</button>';
  html += '<div id="ai-test-msg" class="ai-testmsg"></div>';
  html += "</div>";
  html += '</div>';

  html += "</div>";

  // ⚠ 2026-12-09：这行曾被我的脚本误删（当时把「滚动保持」代码插错到本函数，
  // 删除时连带吃掉了它）。AI 配置页靠它才渲染出来，缺了就是空白。
  box.innerHTML = html;
}

// 显示测试/拉取的结果：ok=true 绿、false 红
function aiResult(text, ok) {
  const box = el("ai-test-msg");
  if (!box) { toast(text, !ok); return; }
  box.className = "ai-testmsg " + (ok ? "ok" : "bad");
  box.textContent = text;
}

async function fetchModels() {
  const name = (el("ai-provider") || {}).value || "";
  aiResult("正在从「" + name + "」拉取模型列表…", true);
  let data = {};
  try {
    const r = await fetch("/api/ai/models?provider=" + encodeURIComponent(name));
    data = await r.json();
    if (!r.ok) data = { ok: false, error: (data && data.detail) || ("HTTP " + r.status) };
  } catch (e) {
    data = { ok: false, error: "请求失败：" + e.message };
  }
  if (!data.ok) {
    aiResult("拉取失败：" + (data.error || "未知错误"), false);
    return;
  }
  const dl = el("ai-models-dl");
  if (dl) {
    dl.innerHTML = (data.models || []).map((m) =>
      '<option value="' + esc(m) + '"></option>').join("");
  }
  aiResult("取到 " + (data.models || []).length + " 个模型 —— "
    + "点输入框右侧下拉箭头选一个", true);
}

async function testAi() {
  const name = (el("ai-provider") || {}).value || "";
  aiResult("正在测试「" + name + "」…（最多 30 秒）", true);
  const data = await apiPost("/api/ai/test", {
    provider: name,
    base_url: (el("ai-base_url") || {}).value || "",
    model: (el("ai-model") || {}).value || "",
  });
  aiResult(data.message || data.error || "没有返回信息", !!data.ok);
  load();
}

async function clearKey() {
  const name = (el("ai-provider") || {}).value || "";
  if (!confirm("清除「" + name + "」的 API Key？")) return;
  const data = await apiPost("/api/ai/key/delete", { provider: name });
  toast(data.message || data.error || "已清除", !data.ok);
  load();
}

// 一个配置项：标签 + 输入框 + 后端给的说明（用户要求每项都有说明）
function aiField(a, key, cn, val, kind) {
  const f = (a.fields || []).find((x) => x.key === key);
  const desc = f ? f.desc : "";
  return '<div class="ai-f">'
    + '<label class="ai-lab" for="ai-' + key + '">' + esc(cn) + "</label>"
    + '<input id="ai-' + key + '" type="' + kind + '" value="' + esc(val) + '">'
    + '<div class="ai-hint">' + esc(desc) + "</div></div>";
}

async function applyProvider() {
  const name = (el("ai-provider") || {}).value || "";
  const data = await apiPost("/api/ai/current", {
    name: name,
    base_url: (el("ai-base_url") || {}).value || "",
    model: (el("ai-model") || {}).value || "",
    timeout: Number((el("ai-timeout") || {}).value || 0),
  });
  toast(data.message || data.error || "已提交", !data.ok);
  load();
}

async function delProvider() {
  const name = (el("ai-provider") || {}).value || "";
  if (!confirm("删除厂商「" + name + "」？")) return;
  const data = await apiPost("/api/ai/provider/delete", { name: name });
  toast(data.message || data.error || "已提交", !data.ok);
  load();
}

async function saveKey() {
  const name = (el("ai-provider") || {}).value || "";
  const val = (el("ai-key") || {}).value || "";
  const data = await apiPost("/api/ai/key", { provider: name, api_key: val });
  toast(data.message || data.error || "已提交", !data.ok);
  load();
}

// 启动浏览器并**自动注入登录态**（2026-11-03 用户要的「一键」）：
// 后端起完 Chrome 会调 `--restore` 注入快照 cookie，所以比普通启动慢（约 10 秒）。
//
// ## 为什么勾了多个就走批量（2026-11-24 用户实拍踩坑）
//
// 用户原话：「我选择林鑫阳和 test 这两个账号启动，还是只有林鑫阳这个浏览器打开」。
// 真因：这个按钮原来看 `browserLabel()` = `HOVER_LABEL || LABEL`，**永远只指向一个**
// 账号——用户勾了 2 个，它只管当前高亮的那一个。而左侧表格上方那个「启动浏览器」
// 才是批量的，两个按钮名字几乎一样、同屏可见，谁都分不清。
//
// 现在的规则（用户 2026-11-24 选方案 C：行为 + 文案都改）：
// - 勾了 **≥2 个** → 走批量接口，把勾选的都起（与左侧批量按钮同一条路）；
// - 勾了 0~1 个 → 保持原行为，只起当前账号（最常见场景，不弹多余确认）。
// 按钮文案也会随勾选数变化（见 `renderBrowserBatch`），不再靠猜。
async function startBrowser() {
  const picked = [...SEL];
  if (picked.length >= 2) {
    // 交给批量那条路：它有「已在跑就跳过 / 逐个等」的完整策略，
    // 也统一写 `batch` 汇总日志（2026-11-24 补的）。
    return batchBrowserAction("start-browser");
  }
  toast("正在启动 Chrome 并注入登录态（约 10 秒）…");
  hideNotice();
  const data = await post("/api/browser/start", { label: browserLabel() });
  if (data && data.ok && data.message) {
    showNotice("✅ " + data.message.replace(/\n/g, "<br>"));
  }
}

// 停浏览器 = **杀 Chrome 进程**，与行内「停止」（停学习任务、Chrome 留着）不是一回事
// （2026-11-06 用户问「两处停止有什么区别」）。有任务在跑时必须先说清后果：
// Chrome 一死，刷课子进程立刻丢 CDP 连接、任务报错退出，那一节的学时可能白刷。
async function stopBrowser() {
  const who = browserLabel();
  const card = ((STATE && STATE.cards) || []).find((c) => c.label === who);
  const running = !!(card && card.job);
  if (running) {
    const ok = confirm("「" + ((card && (card.display || card.label)) || who) +
      "」的学习任务正在跑。\n\n" +
      "停浏览器会关掉 Chrome，任务当场断连、这一节可能刷不完。\n" +
      "只想停刷课、把浏览器留着 → 先点该账号行里的「停止」。\n\n" +
      "仍然要关掉浏览器吗？");
    if (!ok) return;
  }
  await post("/api/browser/stop", { label: who });
}

// ------------------------------------------------- 卡片内批量（2026-11-06 造，2026-11-07 改成"跟表格勾选"）
//
 // 用户原话：「如果是有多个账号，右侧栏的浏览器与会话可以一键启动多个账号吗…
 // 一个一个去点启动并登录，那也挺麻烦的，是否可以优化？」
 //
 // ## 为什么要改（2026-11-07 用户实拍踩坑）
 //
 // 原来这里用**独立的 `BATCH_SEL`**，只有点「全选」才填充 —— 而用户自然会在**表格**
 // 里勾 2 个，然后去点右上角「启动并学习」，结果按钮是灰的（BATCH_SEL 还是空）。
 // 用户原话：「我选几个账号，点击这个不就可以了吗」。
 //
 // 两套勾选同页并存 = 必然踩坑。改成**只留一套**：这张卡片的批量按钮直接读表格的 `SEL`，
 // 卡片里的「全选」也改成填 `SEL`（等价于表头的全选框）。
 //
 // ⚠ 保留 `BATCH_SEL` 这个名字作为 `SEL` 的**别名**（不是新集合），是为了：
 //   ① 老测试/老代码里 `BATCH_SEL` 的引用不至于一改就崩；
 //   ② 语义上仍表达"这张卡片在批量操作哪些账号"。但**永远只有一份数据**。

function batchSelectAll() {
  // 「全选」= 勾选**当前可见且没在跑**的账号（填表格的 SEL，与表头全选框同一份）。
  const shown = visibleCards(STATE || {});
  const pickable = shown.filter((c) => !c.job);
  if (SEL.size && pickable.every((c) => SEL.has(c.label))) {
    SEL.clear();                             // 再点一次 = 取消
  } else {
    SEL.clear();
    pickable.forEach((c) => SEL.add(c.label));
  }
  renderBrowserBatch();
  renderBatchBar(shown);                     // 表格上方那排也跟着变（同一份 SEL）
}

function renderBrowserBatch() {
  // 清掉已经不存在的账号（被删了）
  const cards = (STATE && STATE.cards) || [];
  for (const lab of [...SEL]) {
    if (!cards.some((c) => c.label === lab)) SEL.delete(lab);
  }
  const n = SEL.size;
  const note = el("b-batch-note");
  if (note) {
    // ⚠ 没选中时**置空**（不是写「未选中」）—— 配合 CSS `.b-note:empty{display:none}`，
    // 让这一行完全不占高度，4 个批量按钮才能挤进同一行（2026-11-06 用户要求）。
    // 有选中时显示「已选 N 个（甲、乙…）」，这才是真正需要看的信息。
    const names = [...SEL].slice(0, 5).join("、");
    note.textContent = n
      ? "已选 " + n + " 个：" + names + (n > 5 ? " 等" : "") + "（勾选在上面表格里）"
      : "";
  }
  for (const id of ["btn-bbrowser", "btn-bstudy", "btn-bstopall"]) {
    const b = el(id);
    if (b) b.disabled = n === 0;
  }
  // 「全选」按钮也跟着置灰：可见账号全都不可选（都在跑）时点了也没用
  const selAll = el("btn-ball");
  if (selAll) {
    const pickable = ((STATE && STATE.cards) || []).filter((c) => !c.job);
    selAll.disabled = pickable.length === 0;
  }
  // 右侧「浏览器 → 启动并登录」的文案随勾选数变化 —— **不在这里写**。
  //
  // ⚠ 2026-11-24 用户实拍「按钮一会儿变一会儿变回」的教训：
  // 这个函数和 `renderBrowserFor()`（鼠标划过账号行时也会被调）都想写
  // `#btn-bstart` 的文案，两个来源交替覆盖 → 按钮闪。
  // 现在**只有 `renderBrowserFor()` 一处写它**，判定里已经考虑 `SEL.size`。
  // 这里只负责触发一次重绘，保证勾选变化能立刻反映到按钮上。
  const bstart = el("btn-bstart");
  if (bstart && STATE) {
    const who = (typeof browserLabel === "function" && browserLabel()) ||
                (STATE.label || "");
    const card = (STATE.cards || []).find((c) => c.label === who);
    if (card) renderBrowserFor(STATE, who);
  }
}

async function batchBrowserAction(action) {
  const labels = [...SEL];
  if (!labels.length) return;
  const CN = { "start-browser": "批量启动浏览器", "start-and-study": "一键启动并看视频",
               "stop": "批量停止学习任务" };
  // 提示要等多久（浏览器冷启动 10~40 秒）；「停止」不涉及浏览器，不用吓人
  const slow = action !== "stop";
  // 「本次跑几节」与表格上方的批量「开始学习」用同一个默认值（面板设置 sections_per_run）
  const perRun = Number((STATE && STATE.sections_per_run) || 3) || 3;
  if (!confirm("对选中的 " + labels.length + " 个账号执行「" + CN[action] + "」？\n\n" +
      (slow ? "会**逐个**拉起 Chrome（每个约 10~40 秒，串行），这段时间请不要重复点击。\n"
            : "只停学习任务，浏览器不动。\n") +
      (action === "start-and-study"
        ? "浏览器就绪后会自动开始学习，不用再点「学习」。\n" : "") +
      "账号：" + labels.join("、"))) {
    return;
  }
  const body = { labels: labels, action: action, confirm: true };
  if (action === "start-and-study") {
    // 与表格批量栏一致：允许改本次节数（原来是静默用后端默认 3，用户不知道跑几节）
    const inp = prompt("本次每个账号跑几节？（1~12，默认 " + perRun + "）", String(perRun));
    if (inp === null) return;
    let n = parseInt(inp, 10);
    if (!Number.isFinite(n) || n < 1) n = perRun;
    if (n > 12) n = 12;
    body.max_sections = n;
  }
  if (BUSY) { toast("上一批还没完成，请稍等", true); return; }
  BUSY = true;
  hideNotice();
  toast(slow ? "正在逐个启动浏览器（每个 10~40 秒，请勿重复点击）…" : "正在停止…");
  let data = null;
  try {
    data = await apiPost("/api/accounts/batch", body);
  } finally {
    BUSY = false;
  }
  if (!data) return;
  const realFail = Number(data.failed) || 0;
  const noBrowser = (data.results || []).filter((r) => !r.ok && r.need_browser);
  if (noBrowser.length) {
    showNotice("⚠ " + noBrowser.map((r) =>
      String(r.message || r.label)).join("<br><br>").replace(/\n/g, "<br>"), true);
  } else {
    toast(data.message || data.error || "已提交", realFail > 0);
  }
  if (action === "stop") SEL.clear();      // 停完就没必要保持选中
  load();
}

async function checkSession() {
  toast("正在检查会话（会访问平台一次，稍等）…");
  await post("/api/session/check", { label: browserLabel() });
}

async function restoreSession() {
  toast("正在注入登录态快照（不发请求，稍等）…");
  await post("/api/session/restore", { label: browserLabel() });
}

async function reloginSession() {
  toast("正在用账号密码重登一次（若弹验证码，请在那台浏览器窗口里手输）…");
  await post("/api/session/relogin", { label: browserLabel() });
}

// 两个分区**默认都展开**（2026-11-05 用户：「已完成默认是折叠的，按理默认应该是打开的才对」）。
// 折叠状态记这里而不是只靠 DOM：4 秒轮询会整块重绘，DOM 上的 open 会丢。
const SEC_OPEN = { todo: true, done: true };
let SEC_SIG = "";                              // 数据签名没变就不重建 → 折叠状态、选中文字都不被打扰
// 2026-12-09 用户要求：「做完一个练习，这个位置要在原来操作的那题，
// 不要每次都要从上往下翻，查找，很不方便」。
// 记「上一次看到的练习记录快照」：节ID -> attempt_last_at。
// 下一次重建时对比，**哪节的时间戳变了 = 刚做完那节** -> 滚过去。
let SEC_ATTEMPT_SEEN = {};                     // 纯内存，不落盘、不增长（最多 36 项）
let SEC_SCROLL_ANCHOR = "";                    // 重建前看到的首个可见节ID（保持位置的锚点）

const numv = (v) => { const n = Number(v); return Number.isFinite(n) ? n : 0; };

function barHtml(label, done, total, note) {
  const pct = total > 0 ? Math.min(100, Math.round(done * 100 / total)) : 0;
  return '<div class="bar"><div class="lab"><span>' + esc(label) + '</span><span><b>' +
    esc(done) + "</b> / " + esc(total) + (note ? " · " + esc(note) : "") +
    '</span></div><div class="track" role="progressbar" aria-valuemin="0" ' +
    'aria-valuemax="100" aria-valuenow="' + pct + '"><div class="fill' +
    (pct >= 100 || total === 0 ? "" : " warn") + '" style="width:' + pct +
    '%"></div></div></div>';
}

function secRowClass(row) {
  // 做过练习的行要高亮（2026-12-08 用户要求「再加 C 高亮整行」）。
  // 用**独立 class** 而不是改 s-done：两者语义不同 ——
  // 「已完成」说的是学时，`s-tried` 说的是练习做过。可能同时成立。
  const tried = Number(row.attempt_count || 0) > 0 ? " s-tried" : "";
  if (row.state === "done") return "s-done" + tried;
  return (row.state === "learning" ? "s-learn" : "s-none") + tried;
}

// 一个分区内的表；已完成区不再重复"状态"列，也不给"学这节"
function secTableHtml(rows, withState, state) {
  // ⚠ 2026-11-30 修：`state` 必须**显式传参**，不能靠作用域。
  //
  // 原来签名只有 `(rows, withState)`，但 2026-11-29 我加「看视频时禁用做练习」
  // 时在函数体里写了 `state.label` / `state.jobs` —— 而页面里 `state` 是
  // `load()` 的**局部变量**（`const state = await r.json()`），
  // 全局那个叫 `STATE`（大写）。
  // ⇒ `secTableHtml` 一执行就 `ReferenceError: state is not defined`
  // ⇒ 整个节列表渲染失败，用户看到「学习进度列表为空」（2026-11-30 实拍）。
  //
  // 为什么选显式传参而不是改用全局 `STATE`：
  //   ① 作用域清晰，不会再出现「同名不同域」的混淆；
  //   ② 函数可独立测试（不用先摆好全局）；
  //   ③ 以后要更多状态时加参数即可，不会散落成隐式依赖。
  // ⚠ 2026-12-09：已完成区去掉「操作」列后只有 **3 列**（节/学时/练习），
  // 原来是 4。这里必须同步改，否则分组标题行（`<tr class="grp">`）的
  // `colspan` 算错 -> 那一行宽度和表格对不齐。
  const cols = withState ? 5 : 3;
  const multi = new Set(rows.map(r => r.category || "")).size > 1;
  let lastCat = null;
  // ⚠ 2026-12-09：已完成区**不再输出「操作」列**。
  // 那一列在已完成区永远是「—」（已完成没有「学这节」，练习入口在「练习」列里），
  // 白占宽度。去掉后已完成区 4 列 -> 3 列，配合单列布局宽度更宽裕。
  let html = '<div class="table-wrap"><table><thead><tr><th>节</th>' +
    '<th class="num">学时（已学/要求）</th>' + (withState ? "<th>状态</th>" : "") +
    "<th>练习</th>" + (withState ? "<th>操作</th>" : "") +
    "</tr></thead><tbody>";
  for (const row of rows) {
    const cat = row.category || "";
    if (multi && cat !== lastCat) {          // 多课程/多章节才插分组小标题
      html += '<tr class="grp"><td colspan="' + cols + '">' + esc(cat) + "</td></tr>";
      lastCat = cat;
    }
    // ⚠ 2026-11-29 用户指出「一个账号不能同时看视频 + 做练习」：
    // 后端已加账号锁（gxks_work.py 拿 locks），但**点了才被拒**体验不好。
    // 这里提前判断：该账号有 study 任务在跑时，把「做练习」置灰并说明原因。
    // 注意：只是**禁用 + 提示**，真正拦截仍靠后端锁（防绕过）。
    // ⚠ 判据要用「**这批节属于哪个账号**」。页面里那个全局变量叫 `LABEL`
    // （L1134 `let LABEL = ""`，是当前选中账号），节列表就是按它加载的。
    // 用 `typeof` 兜一层：万一将来改名，也不会因为 ReferenceError 整块渲染崩掉。
    const ownerLabel = (typeof LABEL !== "undefined" && LABEL) ||
                       (state && state.label) || "";
    const studying = ((state && state.jobs) || []).some(
      (j) => j.label === ownerLabel && j.kind === "study" && j.alive);
    const workBtn = row.practice_ready
      ? (studying
          ? '<button disabled title="该账号正在看视频——同账号不能同时看视频 + 做练习' +
            '（两个进程会抢同一个浏览器）。请先等视频结束或点「停止」。">做练习</button>'
          : '<button onclick="doWork(this)" data-id="' + esc(row.exam_id) +
            '" data-sec="' + esc(row.platform_chapter_id) + '" data-name="' +
            esc(row.name) + '">做练习</button>')
      : "";
    const studyBtn = row.state === "done" ? "" :
      '<button onclick="studyOne(' + esc(row.platform_chapter_id) + ')">学这节</button>';
    const ops = (workBtn + " " + studyBtn).trim();
    // data-sid：滚动定位用（2026-12-09）。放在 <tr> 上，重建后能精确找到那一行。
    html += '<tr class="' + secRowClass(row) + '" data-sid="' +
      esc(row.platform_chapter_id) + '"><td>' + esc(row.name) +
      '</td><td class="num">' + esc(row.done_minutes) + " / " +
      esc(row.required_minutes) + "分</td>" +
      (withState ? "<td>" + stateTag(row) + "</td>" : "") +
      "<td>" + practiceCell(row, withState) + "</td>" +
      (withState ? "<td>" + (ops || '<span class="muted">—</span>') + "</td>" : "") +
      "</tr>";
  }
  return html + "</tbody></table></div>";
}

// 课程切换器（2026-11-03）：节列表缓存按课分开存，面板只看一份会永远停在旧课。
// 后端给 state.courses_cached = [{value,name,sections,done,read_at}]。
function renderCourseSelect(state) {
  const sel = el("sel-course");
  if (!sel) return;
  const list = state.courses_cached || [];
  if (!list.length) {
    sel.innerHTML = '<option value="">（没有课程缓存）</option>';
    sel.disabled = true;
    return;
  }
  sel.disabled = false;
  // 当前生效的那份：优先 COURSE，其次后端返回的 course
  const cur = COURSE || state.course || "";
  let html = "";
  for (const c of list) {
    const v = c.value || "";
    const mark = (v === cur) ? " ✓" : "";
    html += '<option value="' + esc(v) + '"' +
      (v === cur ? " selected" : "") + ">" +
      esc(c.name || v || "（未命名）") + " · " + (c.done || 0) + "/" +
      (c.sections || 0) + " 节" + mark + "</option>";
  }
  // 只剩一份时不必显示切换器
  sel.innerHTML = html;
  sel.style.display = list.length > 1 ? "" : "none";
}

function pickCourse(value) {
  COURSE = value || "";
  SEC_SIG = "";            // 换课 → 签名要作废，否则表格不重建
  load();
}

function renderSections(state) {
  const box = el("sections");
  const data = state.sections;
  if (!data || !data.rows) {
    box.innerHTML = '<div class="empty">还没有节列表——点右上角「刷新节列表」' +
      "（会读整个课程，约 1 分钟）。</div>";
    el("sec-meta").textContent = "";
    SEC_SIG = "";
    return;
  }
  const rows = data.rows || [];
  const s = data.summary || {};
  const card = (state.cards || []).find(c => c.label === state.label) || {};
  const course = (rows[0] && rows[0].category) || "";
  // 标题写清「谁的哪门课」：多账号多课程时不写就只剩一个日期，容易看错人
  el("sec-meta").textContent = [card.display || state.label, course,
    "读于 " + (data.read_at || "?")].filter(Boolean).join(" · ");
  // 签名要覆盖**所有会变的数字**（2026-11-03 用户发现刷课时进度不动）：
  // 原来只有 read_at/节数/done/可练习 —— 但刷课中「已完成分钟数」在涨、
  // 「待学分钟数」在降，这些变了签名却不变 → 表格不重建 → 看着像没更新。
  // 加上两个分钟数（以及每节的 done/state 指纹）后，任何学习进展都会触发重建。
  const fp = rows.map(r => numv(r.done_minutes) + ":" + (r.state || "")).join(",");
  const sig = [state.label, data.read_at, rows.length, s.done, s.practice_ready,
               s.minutes_done, fp].join("|");
  if (sig === SEC_SIG) return;    // 数据没变就别重建，否则折叠区会每 4 秒弹回
  SEC_SIG = sig;

  // 学时口径：每节算 min(已学, 要求)。1.1 要求 45 而实际播了 236，
  // 直接求和会把总进度顶到 165%（543/340），看着像 bug
  const eff = rows.reduce((a, r) =>
    a + Math.min(numv(r.done_minutes), numv(r.required_minutes)), 0);
  const need = rows.reduce((a, r) => a + numv(r.required_minutes), 0);
  const played = rows.reduce((a, r) => a + numv(r.done_minutes), 0);
  const doneRows = rows.filter(r => r.state === "done");
  // ⚠ 排序**不能用 `idx`**（2026-11-03 用户实拍：待学区乱序）：
  // 缓存里的 `idx` 是**每页重新从 0 编号**的（见 `gxks_sections._slim(raw, page)`），
  // 所以第 2 页的 idx 又是 0,1,2… → 跨页交错 → 排成 3.4、4.5、3.5、4.6、3.6…
  //
  // 平台真实顺序 = 节名里的**章节号**（"3.4 当代中国军事思想" → 3.4），
  // 这是用户认的顺序（先 3.x 再 4.x）。没有章节号时退回节 ID（实测连号递增），
  // 再没有才用 idx。
  const orderKey = (r) => {
    const m = String(r.name || "").match(/(\d+)\.(\d+)/);
    if (m) return parseInt(m[1], 10) * 10000 + parseInt(m[2], 10);
    const id = parseInt(r.platform_chapter_id, 10);
    if (Number.isFinite(id)) return id;
    return 1e9 + numv(r.idx);
  };
  const byOrder = (a, b) => orderKey(a) - orderKey(b);
  // ⚠ 「学习中」**不置顶**：置顶会把一节从它的章节位置挪走，待学区顺序又乱了
  // （用户 2026-11-03：「待学区里面的内容不是按顺序排列的吗？」）。
  // 「正在学」靠行首的琥珀色状态条 + 「学习中」标签表达，位置不动。
  const todoRows = rows.filter(r => r.state !== "done").sort(byOrder);
  const doneRowsOrdered = doneRows.slice().sort(byOrder);
  const todoLeft = todoRows.reduce((a, r) =>
    a + Math.max(0, numv(r.required_minutes) - numv(r.done_minutes)), 0);
  // **正在学第几节**（2026-11-08 用户要求：「待学这边应该显示的是全部是多少节，
  // 正在学第几节」）。序号取它在**待学列表里的位置**（1 起），不是平台节号 ——
  // 用户要的是「还差 29 节里正在做第几个」这种进度感。
  // 没有 learning 行（任务没跑 / 已停）就不写这一段，不显示假序号。
  const learningRow = todoRows.find(r => r.state === "learning");
  const learningNo = learningRow ? todoRows.indexOf(learningRow) + 1 : 0;

  // ⚠ 缓存不全时**不能拿缓存行数当分母**（2026-11-08 用户：「7/8 节是有问题的吧」）：
  // 那会把「已学 7 节」画成 87% 满格，看着像快学完了。此时进度条按「已学节数」
  // 画成不确定态（分母 = 已知行数但标注不全），并把总节数写「?」。
  const totalKnown = !card.sections_partial;
  let html = '<div class="bars">' +
    barHtml("节数", doneRows.length, rows.length,
            totalKnown ? "" : "缓存不全，总节数未知（点「刷新节列表」补全）") +
    barHtml("学时", eff, need, played > eff ? "实际播放 " + played + " 分" : "") +
    "</div>";
  html += '<div class="row" style="margin-bottom:2px">' +
    '<span class="tag t-done">已完成 ' + doneRows.length + " 节</span>" +
    '<span class="tag ' + (todoRows.length ? "t-learn" : "t-none") + '">待学 ' +
    todoRows.length + " 节</span>" +
    // 「正在学第几节」（2026-11-08 用户要求）：一眼看出待学总量与当前进度，
    // 不用去列表里数。序号 = 待学列表里的位置。
    (learningRow
      ? '<span class="tag t-learn" title="待学共 ' + todoRows.length +
        ' 节；正在学其中第 ' + learningNo + ' 节：' + esc(learningRow.name) + '">' +
        "正在学第 " + learningNo + " / " + todoRows.length + " 节</span>"
      : "") +
    '<span class="tag t-bank">可做练习 ' + (s.practice_ready || 0) + "</span>" +
    (data.pager ? '<span class="muted">平台分页 ' + esc(data.pager.current) + " / " +
      esc(data.pager.total) + "</span>" : "") +
    // ⚠ 缓存不完整提示（2026-11-08 用户实拍：test 显示「7/8 节」，
    // 但平台那门课其实有 36 节 —— 因为这份缓存只由刷课脚本逐节回写产生，
    // 从没跑过「刷新节列表」，所以行数 ≠ 课程总节数）。
    // 不加这条提示，用户会以为这门课只有 8 节、已经快学完了。
    (card.sections_partial
      ? '<span class="tag t-low" title="这份缓存只包含刷课脚本经手过的节，不是课程全量。' +
        '点右上角「刷新节列表」读完整列表（约 1 分钟）">⚠ 缓存不全，请刷新</span>'
      : "") +
    "</div>";

  // 待学 / 已完成并排（宽屏两列、窄屏自动堆叠），见 CSS .sec-cols。
  // 上下堆叠时两区各要滚动一次；并排后一屏能同时看到"还差什么"和"已做完什么"。
  // 空态提示要**说清是哪种空**（2026-11-03 用户看到"待学区已清空"一头雾水：
  // 其实缓存的是另一门课（旧课全学完），不是当前这门课学完了）。
  const learnedAll = doneRows.length > 0 && todoRows.length === 0;
  const todoEmptyMsg = learnedAll
    ? '<div class="empty">这份缓存里的 ' + doneRows.length + " 节都已完成。" +
      "如果当前在学的是<b>另一门课</b>，点右上角「刷新节列表」换成那门课的节列表。</div>"
    : '<div class="empty">这份缓存里没有待学的节。点右上角「刷新节列表」重新读一次当前课程。</div>';
  html += '<div class="sec-cols">';
  html += '<details class="blk todo" data-blk="todo"' +
    (SEC_OPEN.todo ? " open" : "") + "><summary>待学" +
    '<span class="sum">共 ' + todoRows.length + " 节 · 还差 " + todoLeft + " 分钟" +
    // 正在学哪一节也写进标题（2026-11-08 用户要求），折叠时也看得到
    (learningRow ? " · 正在学第 " + learningNo + " 节" : "") +
    "</span></summary><div class=\"body\">" +
    (todoRows.length ? secTableHtml(todoRows, true, state) : todoEmptyMsg) +
    "</div></details>";
  html += '<details class="blk" data-blk="done"' +
    (SEC_OPEN.done ? " open" : "") + "><summary>已完成" +
    '<span class="sum">' + doneRows.length + " 节 · " +
    doneRows.reduce((a, r) => a + numv(r.required_minutes), 0) +
    ' 分钟</span></summary><div class="body">' +
    (doneRows.length ? secTableHtml(doneRowsOrdered, false, state)
      : '<div class="empty">还没有学完的节。</div>') +
    "</div></details>";
  html += "</div>";

  // ===== 滚动保持 + 定位到刚做完的那节（2026-12-09 用户要求）=====
  //
  // 用户原话：「做完一个练习，这个位置要在原来操作的那题，
  //           不要每次都要从上往下翻，查找，很不方便」
  //
  // ## 两个需求分开处理（不能只做一个）
  //
  // ① **保持当前位置**：整块重建（`innerHTML`）会让滚动回到顶部。
  //    重建前记住「首个可见的那一节」，重建后滚回它的位置。
  // ② **跳到刚做完那节**：对比 `attempt_last_at` 有无变化，
  //    变了就是刚交卷的那节 → 滚过去并闪一下高亮。优先于 ①。
  //
  // 用**节 ID** 当锚点而不是像素：行高随内容换行变化，像素锚点重建后会偏。
  //
  // ⚠ 2026-12-09 教训：我第一次用 `html += "</div>";\n  box.innerHTML = html;\n}`
  //   当锚点插入，那串在文件里出现多次（`renderAi` 也是），
  //   `replace(..., 1)` 换到了**第一个** → 代码插进 renderAi、还吃掉了它的
  //   `box.innerHTML` → 学习进度与 AI 配置页双双空白。
  //   **教训：跨函数插入必须用函数边界定位，不能用短字符串锚点。**

  // ① 重建前：取「当前第一个可见的节ID」当锚点
  try {
    const wrap = box.querySelector(".table-wrap");
    const prevRows = box.querySelectorAll("tr[data-sid]");
    if (wrap && prevRows.length) {
      const wrapTop = wrap.getBoundingClientRect().top;
      for (const tr of prevRows) {
        if (tr.getBoundingClientRect().bottom > wrapTop) {
          SEC_SCROLL_ANCHOR = tr.getAttribute("data-sid") || "";
          break;
        }
      }
    }
  } catch (e) { /* 取不到就当没锚点，不影响渲染 */ }

  // ② 检测「刚做完的那节」：attempt_last_at 变了的
  let justTried = "";
  for (const row of rows) {
    const sid = String(row.platform_chapter_id || "");
    const at = String(row.attempt_last_at || "");
    if (!sid) continue;
    const prev = SEC_ATTEMPT_SEEN[sid];
    if (at && prev !== undefined && prev !== at) justTried = sid;
    if (at) SEC_ATTEMPT_SEEN[sid] = at;
    else if (prev === undefined) SEC_ATTEMPT_SEEN[sid] = "";
  }

  box.innerHTML = html;

  // ③ 重建后：优先滚到刚做完那节；否则回到锚点那节
  const target = justTried || SEC_SCROLL_ANCHOR;
  if (target) {
    try {
      const tr = box.querySelector('tr[data-sid="' + target + '"]');
      if (tr) {
        tr.scrollIntoView({block: "center", behavior: justTried ? "smooth" : "auto"});
        if (justTried) {
          tr.classList.add("s-flash");
          setTimeout(() => tr.classList.remove("s-flash"), 1600);
        }
      }
    } catch (e) { /* 找不到就保持原样，不报错 */ }
  }
  SEC_SCROLL_ANCHOR = "";
}

async function refreshSections() {
  // 带上当前显示的课程 value：B1 之后缓存按课程分开，不带就会写到"无课程"那份去。
  // ⚠ 优先用用户选的 COURSE，而不是 STATE.course：后者是后端**这次读到**的，
  // 用户切到另一门课时它还没变，会把新课写进旧课的文件（2026-11-03）。
  const data = await post("/api/sections/refresh",
    { course: COURSE || (STATE && STATE.course) || "" });
  // 浏览器没开：后端**提前拦下**（不白跑一分钟），这里给出可点的下一步
  if (data && data.need_browser) {
    showNotice("⚠ " + esc(data.error).replace(/\n/g, "<br>") +
      '<button class="mini primary" onclick="startBrowser()">启动浏览器并登录</button>', true);
  }
}

async function refreshSectionsFor(label, course) {
  const data = await post("/api/sections/refresh",
    { label: label, course: course || "" });
  if (data && data.need_browser) {
    showNotice("⚠ " + esc(data.error).replace(/\n/g, "<br>") +
      '<button class="mini primary" onclick="startBrowser()">启动浏览器并登录</button>', true);
  }
}

function confirmWorkSubmit() {
  const rv = (STATE && STATE.work_review);
  if (!rv || !rv.exercise_id) { toast("没有正在等确认的练习"); return; }
  apiPost("/api/work/submit", { label: LABEL, exercise_id: rv.exercise_id })
    .then((data) => { toast(data.message || data.error || "已提交", !data.ok); });
}

function doWork(btn) {
  post("/api/work", { exercise_id: btn.dataset.id, section_id: btn.dataset.sec,
    section_name: btn.dataset.name });
}

function studyOne(sectionId) {
  post("/api/study", { max_sections: 1, sections: String(sectionId) });
}

// 二次验证结果（2026-11-28 用户要求「交卷前二次验证」）。
//
// 意义：AI 答完再让模型自己**换个角色复核一遍**。实测 1.6 第 2 题
// 「2025年是海军成立75周年」，AI 自己算出「2024 年为 75 周年，题目表述有误」
// 却仍答「对」——这类"替题目圆场"的错，二次验证能抓出来。
//
// 注意：**不一致时答案不会自动改**（保留第一遍），只在这里提示你复核。
function verifyCell(q) {
  const v = q.verify;
  if (!v) {
    // 题库命中的题不验（平台官方答案是权威）
    return q.source === "bank"
      ? '<span class="muted">题库答案，无需验</span>'
      : '<span class="muted">—</span>';
  }
  if (v.error) return '<span class="tag t-low" title="' + esc(v.error) + '">验证出错</span>';
  if (v.agree === true) return '<span class="tag t-bank">✓ 一致</span>';
  if (v.agree === false) {
    return '<span class="tag t-low" title="' +
      esc((v.reason || "") + " 它认为是：" + (v.suggested || []).join("/")) +
      '">⚠ 不一致</span>' +
      '<span class="muted"> 它认为 ' + esc((v.suggested || []).join("/") || "—") + "</span>";
  }
  return '<span class="muted">未表态</span>';
}


function renderWork(state) {
  const w = state.work;
  const box = el("work");
  if (!w || !w.questions) {
    box.innerHTML = '<div class="empty">还没有作答记录。点节列表里的「做练习」后，' +
      "这里会逐题列出 AI 填了什么，方便你核对后再去交卷。</div>";
    el("work-meta").textContent = "";
    return;
  }
  const s = w.summary || {};
  el("work-meta").textContent = (w.section_name || w.section_id || "") +
    " · 练习 #" + (w.exercise_id || "") + " · " + (w.filled ? "已回填" : "仅出答案") +
    " · 题库 " + (s.bank || 0) + " / AI " + (s.ai || 0) +
    (state.auto_submit ? " · 自动交卷：开" : " · 自动交卷：关");
  let html = '<div class="table-wrap"><table><thead><tr><th class="num">题号</th>' +
    "<th>题干</th><th>答案</th><th>来源</th><th>置信度</th><th>二次验证</th>" +
    "</tr></thead><tbody>";
  for (const q of w.questions) {
    const src = q.source === "bank"
      ? '<span class="tag t-bank">题库</span>'
      : '<span class="tag t-ai">AI</span>';
    const conf = q.source === "bank" ? "—" :
      '<span class="tag ' + (q.confidence < 0.7 ? "t-low" : "t-ai") + '">' +
      Math.round((q.confidence || 0) * 100) + "%</span>";
    html += "<tr><td class=num>" + esc(q.ordinal) + "</td>" +
      '<td><span class="stem" title="' + esc(q.stem) + '">' + esc(q.stem) +
      '</span><span class="muted" title="' +
      esc((q.options || []).join(" / ")) + '">' +
      esc((q.options || []).length) + " 个选项</span></td>" +
      '<td class="ans">' + esc(q.answer_text) + "</td><td>" + src +
      "</td><td>" + conf + "</td><td>" + verifyCell(q) + "</td></tr>";
  }
  html += "</tbody></table></div>";
  html += '<div class="muted" style="margin-top:8px">' +
    "答案已经填进浏览器页面（未提交）。请到那个 Chrome 窗口核对，确认无误后" +
    "<b>自己点「交卷」</b>——脚本连着浏览器时点交卷会点不动。</div>";
  // G-6（2026-11-25 用户拍板）：人工复核交卷。填完等确认 → 你核对 → 点「确认交卷」。
  // 按钮只在「有练习在等确认」时出现；点了调 /api/work/submit 把信号发给后台驻留的脚本。
  const rv = state.work_review;
  if (rv && rv.exercise_id) {
    html += '<div class="work-review-box"><span class="tag t-low">练习 #' +
      esc(rv.exercise_id) + ' 已填完</span>' +
      '<span class="muted">请在上方逐题表核对，无误后到浏览器窗口手动点「交卷」，' +
      '再点这里让脚本回收标准答案入库</span>' +
      '<button class="mini primary" onclick="confirmWorkSubmit()">确认交卷并入库</button></div>';
  }
  // G-8（2026-11-11 用户要求）：待确认清单。要求三件事 ——
  //   ① 明确告诉「哪个章节哪里出问题」→ 每行写出 节名/第几题/原因
  //   ② 记录留痕可查 → 数据来自 gx_pending 表（后端已带 pending/pending_counts）
  //   ③ 可跳过继续下一题 → 不阻塞任务；这里只做展示与标记
  html += renderPendingBlock(state);
  box.innerHTML = html;
}

// G-8：待确认清单。`state.pending` 只含**当前账号**（后端按 label 过滤），
// `state.pending_counts` 是**全部账号**的合计（顶部红点用）。
function renderPendingBlock(state) {
  const rows = (state && state.pending) || [];
  const verified = (state && state.verified) || [];
  const counts = (state && state.pending_counts) || {};
  const total = Number(counts.__total__ || 0);
  // ⚠ 2026-11-27：原来 `if (!rows.length && !total) return ""` ——
  // 平台标准答案把待确认项全自动核验后，pending 变空，整块就消失了，
  // 用户看不到「已经核验过了」（以为核验没发生）。所以 verified 非空也要显示。
  if (!rows.length && !total && !verified.length) return "";
  const REASON_CN = {
    ai_used: "AI 生成（无平台标准答案）",
    no_site_answer: "题库无标准答案",
    low_confidence: "模型自评不太确定",
    type_blocked: "题型未实测",
    check_mismatch: "回填回读不一致",
    subjective: "主观题（需人工核对）",
  };
  let h = '<div class="pending-box"><div class="pending-head">' +
    '<span class="tag t-low">待确认 ' + esc(total) + " 题</span>" +
    '<span class="muted">确认前不要交卷；可跳过继续下一题，任务不会被卡住</span>' +
    "</div>";
  if (rows.length) {
    h += '<div class="table-wrap"><table><thead><tr>' +
      "<th>节</th><th class=num>题</th><th>原因</th><th>题干</th><th>时间</th>" +
      "</tr></thead><tbody>";
    for (const r of rows) {
      const reasons = (r.risk && r.risk.reasons) || [r.reason];
      const why = reasons.map((x) => REASON_CN[x] || x).join("、");
      h += "<tr><td>" + esc(r.section_name || r.section_id || "—") +
        "</td><td class=num>" + esc(r.question_ordinal) + "</td>" +
        '<td><span class="tag t-low" title="' + esc(why) + '">' +
        esc(REASON_CN[r.reason] || r.reason) + "</span></td>" +
        '<td><span class="stem" title="' + esc(r.stem) + '">' +
        esc(r.stem) + "</span></td>" +
        '<td class="muted">' + esc((r.created_at || "").slice(5, 16)) + "</td></tr>";
    }
    h += "</tbody></table></div>";
  }
  // 平台判分页给了标准答案 → 这些题已被自动核验（无需人工再核）
  if (verified.length) {
    h += '<div class="muted" style="margin-top:8px">' +
      '<span class="tag t-done">已自动核验 ' + esc(verified.length) + " 题</span> " +
      "平台判分页给出了标准答案（官方答案），这些题不需要你人工核对。</div>";
    h += '<div class="table-wrap"><table><thead><tr>' +
      "<th>节</th><th class=num>题</th><th>状态</th><th>题干</th>" +
      "</tr></thead><tbody>";
    for (const r of verified) {
      h += "<tr><td>" + esc(r.section_name || r.section_id || "—") +
        "</td><td class=num>" + esc(r.question_ordinal) + "</td>" +
        '<td><span class="tag t-done">已核验</span></td>' +
        '<td><span class="stem" title="' + esc(r.stem) + '">' +
        esc(r.stem) + "</span></td></tr>";
    }
    h += "</tbody></table></div>";
  }
  return h + "</div>";
}

const ACTION_CN = { "study-start": "开始学习", "study-done": "学时达标",
  "study-stop": "停止学习", "work-open": "打开练习", "work-fill": "回填完成",
  "work-review": "待确认", "work-verify": "核对通过", "work-skip": "跳过该题",
  "work-submit": "交卷", "sections-read": "刷新节列表", "stop": "停止",
  "browser-start": "启动浏览器", "browser-stop": "停止浏览器",
  "session-check": "检查会话", "session-restore": "恢复登录",
  "session-relogin": "重新登录", "account-add": "新增账号",
  "account-edit": "修改账号", "account-toggle": "启停账号",
  "account-del": "删除账号", "batch": "批量操作", "error": "出错" };

function renderOps(state) {
  const rows = state.ops || [];
  if (!rows.length) { el("ops").innerHTML = '<div class="empty">暂无记录</div>'; return; }
  // 「账号」列（2026-11-24 用户要求：「这个操作记录里面最好在合适的位置加上是谁操作的」）。
  // 后端现在查**全部账号**（原来只查当前选中账号，所以那列没意义）。
  // 显示名优先（用户认得的是「林鑫阳」不是 `default`）；批量动作没有归属账号 → 「(批量)」。
  const cards = (state.cards || []);
  const nameOf = (lab) => {
    if (!lab) return "(批量)";
    const c = cards.find((x) => x.label === lab);
    return (c && (c.display || c.label)) || lab;
  };
  let html = '<div class="table-wrap"><table><thead><tr><th>时间</th><th>账号</th>' +
    "<th>动作</th><th>结果</th><th>详情</th></tr></thead><tbody>";
  for (const r of rows) {
    const bad = r.result !== "ok";
    html += "<tr><td class=num>" + esc((r.at || "").slice(5)) + "</td><td>" +
      esc(nameOf(r.account_label)) + "</td><td>" +
      esc(ACTION_CN[r.action] || r.action) + "</td><td>" +
      (bad ? '<span class="tag t-low">失败</span>' : '<span class="tag t-done">成功</span>') +
      "</td><td>" + esc(r.detail) +
      (r.code ? ' <span class="muted">[' + esc(r.code) + "]</span>" : "") +
      "</td></tr>";
  }
  el("ops").innerHTML = html + "</tbody></table></div>";
}

// 运行日志（用户 2026-11-02：「黑色的刷课进程记录……单独一块」）。
// 数据来自 state.jobs[].tail —— 后端已经在读日志文件的尾巴，这里只负责展示。
// 当前选中账号的任务优先显示；其他账号的任务折叠在后面，避免多任务时刷屏。
//
// ⚠ **2026-11-04 改为 SSE 推送 + 增量追加**（用户：「日志为何要4秒一刷新呢？
// 只要有就更新不是更好吗」）：
//   - 后端 `/api/events` 推「新增内容」，这里**只追加新行**，不再整块重绘；
//   - 整块重绘正是滚动跳动的根源（`innerHTML` 一换，滚动位置就重置）。
//   - `/api/state` 的 4 秒轮询**保留**（进度条、账号状态仍需要），
//     但它**不再负责日志**（`renderRunLog` 只在 SSE 断开时兜底重建）。
const LOG_LINES = new Map();     // "label|kind" -> 行数组（倒序：索引 0 = 最新）
const LOG_JOBS = new Map();      // "label|kind" -> {label, kind, since, ended_at, alive}
// T5（2026-11-08）：合并流需要跨桶的**统一到达顺序**。
// 每行记一个自增序号，合并时按序号倒序（最新在上），不依赖日志文本里的时间戳
// （tick / 平台回读的格式不统一，解析时间戳不可靠）。
const LOG_MERGED = [];           // [{seq, label, kind, text}]，追加顺序 = 到达顺序
let LOG_SEQ = 0;
let LOG_MODE = "merged";         // "merged" | "single"（用户可在工具条切换）
// ⚠ LOG_FILTER 在**两种模式**下都生效，但语义不同（2026-11-08 修 bug）：
//   - merged：过滤合并流，空 = 全部账号；
//   - single：决定「看哪个账号的日志」，空 = 跟随当前选中账号 LABEL。
// 原来只在 merged 下渲染下拉、single 下 disabled → 用户切到单账号后
// 下拉是空的灰的，且没法选第二个账号（只能点账号表行），实拍反馈。
let LOG_FILTER = "";

// 日志滚动状态（2026-11-07，用户第二次反馈「往下查日志又被刷新」）
//
// `RUNLOG_FOLLOW`：是否跟随最新（贴在顶部 = 跟随）。
// `LOG_ANCHOR`：`"label|kind" -> 视口顶部那行在数组里的索引`（滚下去看历史时记它）。
// `RUNLOG_ANCHOR_LINE`：当前正在看的行号（滚动事件里更新）。
//
// 为什么用**行号**而不是 `scrollTop` 像素：新日志插在**顶部**，
// 会让内容整体下移一行；像素偏移不变 = 你眼前的内容变成"更早一行"，
// 每次 tick 都要滑一下。按行号回滚才稳。
let RUNLOG_FOLLOW = true;
const LOG_ANCHOR = new Map();
let RUNLOG_ANCHOR_LINE = 0;

// 日志的键：`label|kind`（2026-11-05 复核修）
// ⚠ 原来只按 `label` → 同一账号的 study 与 sections 两个任务的日志会**混在一起**
// （后端 SSE 已经按 `label|kind` 分流推送，前端不跟上的话两边对不上）。
const logKey = (label, kind) => String(label || "") + "|" + String(kind || "");

// 当前该显示哪个任务：本账号**在跑**的优先（study > work > sections），
// 没有在跑的再回退到「刚结束」的那条。
function pickLogJob(jobs, label) {
  const mine = (jobs || []).filter((j) => j.label === label);
  const order = { study: 0, work: 1, sections: 2 };
  const rank = (j) => order[j.kind] ?? 9;
  const live = mine.filter((j) => j.alive).sort((a, b) => rank(a) - rank(b));
  if (live.length) return live[0];
  if (mine.length) return mine.sort((a, b) => rank(a) - rank(b))[0];
  return (jobs || []).find((j) => j.alive) || (jobs || [])[0];
}

// 用 SSE 收到的增量文本追加到对应「账号+任务」的日志区
function appendLogLines(label, kind, text) {
  const lines = String(text || "").split(/\r?\n/).filter((s) => s.length);
  if (!lines.length) return;
  const key = logKey(label, kind);
  let arr = LOG_LINES.get(key);
  if (!arr) { arr = []; LOG_LINES.set(key, arr); }
  // **倒序**：新行插到最前面 → 最新永远在最上面（用户要求）
  for (const ln of lines) arr.unshift(ln);
  // 只保留最近 400 行，避免长时间运行后 DOM 过大
  if (arr.length > 400) arr.length = 400;
  // T5：同一批行也喂给合并流（按到达顺序编号，跨桶排序用）
  for (const ln of lines) {
    LOG_MERGED.push({ seq: ++LOG_SEQ, label: label, kind: kind, text: ln });
  }
  if (LOG_MERGED.length > 1200) LOG_MERGED.splice(0, LOG_MERGED.length - 1200);
  // 合并流下**任何账号**来新行都要重绘；单账号下只重绘当前任务
  if (LOG_MODE === "merged") { renderLogBox(); return; }
  // single 模式下「当前看的账号」可能由 #log-filter 指定，不再是 LABEL
  const viewLabel = LOG_FILTER || LABEL;
  const cur = pickLogJob((STATE && STATE.jobs) || [], viewLabel);
  if (cur && logKey(cur.label, cur.kind) === key) renderLogBox();
}

// 日志标题栏：**账号徽标 + 任务类型 + 状态**（2026-11-07 用户：「看不出是谁的日志」）
//
// 原来只有一行小字 `· default（study 起于 22:41）`，多账号同时跑时分不清。
// 现在给带底色的账号徽标（显示名优先，代号作小字），再配任务类型与运行状态。
// `renderLogBox` 与 `renderRunLog` 两个渲染路径共用这一份，避免两处写法再分家。
function logMetaHtml(job, running) {
  if (!job) return "";
  const who = String(job.label || "");
  const disp = ((STATE && STATE.cards) || []).find((c) => c.label === who) || {};
  const name = disp.display || who;
  return '<span class="runlog-who">' + esc(name) +
    (name !== who ? '<span class="runlog-lab">' + esc(who) + "</span>" : "") +
    "</span>" +
    '<span class="runlog-kind">' + esc(job.kind || "study") + "</span>" +
    (running
      ? '<span class="muted">起于 ' + esc(job.since || "?") + "，实时推送</span>"
      : '<span class="muted">已结束（' + esc(job.since || "?") + " → " +
        esc(job.ended_at || "?") + "）· 这是最后一次的输出</span>");
}

// T5：账号显示名（合并流前缀用），没有卡片时退回代号
function logWho(label) {
  const c = ((STATE && STATE.cards) || []).find((x) => x.label === label);
  return (c && c.display) || label || "?";
}

// T5：合并流的**纯数据层** —— 按到达序号倒序（最新在上），可按账号过滤。
// 每行产出 `{seq, prefix, text}`；前缀 [账号·课程]，课程取该账号当前缓存的 course。
function mergedLogRows() {
  const cards = (STATE && STATE.cards) || [];
  return LOG_MERGED
    .filter((r) => !LOG_FILTER || r.label === LOG_FILTER)
    .slice().reverse()                       // 倒序：最新在上
    .map((r) => {
      const c = cards.find((x) => x.label === r.label) || {};
      const course = c.course_value || c.course || "";
      const prefix = "[" + logWho(r.label) + (course ? "·" + course : "") +
        (r.kind && r.kind !== "study" ? "·" + r.kind : "") + "]";
      return { seq: r.seq, prefix: prefix, text: r.text };
    });
}

// T5：过滤下拉的选项来自**账号表**（全量），不受当前选中账号影响。
// 2026-11-08 修 bug：原来只在 merged 模式调用 → single 模式下下拉空白且 disabled。
// 现在两种模式都渲染；账号多时用 #log-filter-q 做本地即时过滤。
function renderLogFilter() {
  const sel = el("log-filter");
  if (!sel) return;
  const cards = (STATE && STATE.cards) || [];
  const qEl = el("log-filter-q");
  const q = ((qEl && qEl.value) || "").trim().toLowerCase();
  // single 模式下「全部账号」不是合法选项（那是合并流的入口，由 #log-mode 管），
  // 不显示它，避免用户选了却没反应。
  const isSingle = LOG_MODE === "single";
  let html = isSingle ? "" : '<option value="">全部账号</option>';
  let shown = 0;
  for (const c of cards) {
    const name = String(c.display || c.label || "");
    if (q && !name.toLowerCase().includes(q) &&
        !String(c.label || "").toLowerCase().includes(q)) continue;
    const v = esc(c.label);
    html += '<option value="' + v + '"' +
      (LOG_FILTER === c.label ? " selected" : "") + ">" +
      esc(name) + "</option>";
    shown++;
  }
  if (isSingle && !shown) html = '<option value="">（没有匹配的账号）</option>';
  if (!isSingle && q && !shown) html += '<option value="" disabled>（无匹配）</option>';
  sel.innerHTML = html;
  // ⚠ 不再 disabled：single 模式下它是「选看哪个账号」的唯一入口。
  sel.disabled = false;
  sel.title = isSingle ? "选要看哪个账号的日志（切换后立刻生效）"
                       : "只看某个账号的日志；空 = 全部账号";
  if (qEl) qEl.style.display = cards.length > 12 ? "" : "none";
  const mode = el("log-mode");
  if (mode && mode.value !== LOG_MODE) mode.value = LOG_MODE;
}

// 下拉选择：merged = 过滤；single = 换要看的账号（不必去点账号表行）
function setLogFilter(v) {
  LOG_FILTER = v || "";
  renderLogBox();
}

// T5：模式切换。清锚点、恢复跟随（换视图后旧行号无意义）。
function setLogMode(v) {
  LOG_MODE = (v === "single") ? "single" : "merged";
  // 切到单账号时若过滤值为空，默认跟随当前选中账号；切回合并流则清空过滤
  if (LOG_MODE === "single") {
    if (!LOG_FILTER) LOG_FILTER = LABEL || "";
  } else {
    if (LOG_FILTER === LABEL) LOG_FILTER = "";
  }
  RUNLOG_FOLLOW = true;
  LOG_ANCHOR.clear();
  renderLogFilter();
  renderLogBox();
}

// T5：合并流的渲染器。与单账号版**并列**，LOG_LINES 分桶原样保留 →
// 切回「单账号」零成本，出问题也只影响这一个新函数。
function renderMergedLogBox() {
  const box = el("runlog"), meta = el("runlog-meta");
  if (!box) return;
  const rows = mergedLogRows();
  const jobs = (STATE && STATE.jobs) || [];
  const live = jobs.filter((j) => j.alive);
  if (meta) {
    meta.innerHTML = '<span class="runlog-who">全部账号</span>' +
      '<span class="runlog-kind">合并流</span>' +
      '<span class="muted">' + (LOG_FILTER ? "只看 " + esc(logWho(LOG_FILTER)) + " · " : "") +
      (live.length ? live.length + " 个任务在跑" : "无运行中任务") + " · 共 " +
      rows.length + " 行</span>";
  }
  // ⚠ 滚动锚点按**全局行号**（合并流里一行就是一个全局序号），
  // 与单账号版的 `LOG_ANCHOR` 分开存，互不清空。
  const keepTop = box.scrollTop;
  const wasAtTop = keepTop < 24 && RUNLOG_FOLLOW;
  const pre = box.querySelector("pre");
  const lh = (pre && parseFloat(getComputedStyle(pre).lineHeight)) || 18.75;
  const anchorLine = wasAtTop ? undefined : Math.round(keepTop / lh);
  const text = rows.length
    ? rows.map((r) => esc(r.prefix) + " " + esc(r.text)).join("\n")
    : "（还没有日志。合并流会把所有账号的刷课 / 练习 / 刷新输出按到达顺序混在一起。）";
  box.innerHTML = '<div class="runlog-hint">↓ 最新在上；每行前缀 [账号·课程]' +
    (RUNLOG_FOLLOW ? "" :
      '<button class="mini" type="button" style="margin-left:8px" ' +
      'onclick="scrolledToTop()">↑ 回到最新（已暂停跟随）</button>') +
    "</div><pre>" + text + "</pre>";
  // 新行插在顶部 → 未跟随（在看历史）时按「新增了多少行」把锚点往下挪，
  // 这样眼前那一行不会被挤走（11-07 修的滚动不打断，在合并流下同样成立）。
  const prevCount = (typeof MERGED_SHOWN_COUNT === "number") ? MERGED_SHOWN_COUNT : rows.length;
  const added = Math.max(0, rows.length - prevCount);
  MERGED_SHOWN_COUNT = rows.length;
  box.scrollTop = wasAtTop ? 0
    : (anchorLine !== undefined ? (anchorLine + added) * lh : keepTop);
}
let MERGED_SHOWN_COUNT = 0;

function renderLogBox() {
  if (LOG_MODE === "merged") { renderMergedLogBox(); return; }
  const box = el("runlog"), meta = el("runlog-meta");
  if (!box) return;
  // ⚠ single 模式下看哪个账号，由 #log-filter 决定（不必去点账号表行）；
  // 过滤值为空时退回当前选中账号 LABEL。2026-11-08 修「第二个账号切不过去」。
  const label = (LOG_MODE === "single" && LOG_FILTER) ? LOG_FILTER : LABEL;
  const job = pickLogJob((STATE && STATE.jobs) || [], label);
  const key = job ? logKey(job.label, job.kind) : logKey(label, "study");
  const arr = LOG_LINES.get(key) || [];
  if (!arr.length && !job) {
    box.innerHTML = '<div class="empty">当前没有运行中的任务（刷课 / 做练习 / 刷新节列表的实时输出会显示在这里）。</div>';
    if (meta) meta.textContent = "";
    return;
  }
  const running = job ? job.alive !== false : false;
  if (meta) meta.innerHTML = job ? logMetaHtml(job, running) : "";
  // 保留滚动位置：用户在往下翻看历史时，别把他拽回顶部（锚点行号，不是像素）
  const keepTop = box.scrollTop;
  const wasAtTop = keepTop < 24 && RUNLOG_FOLLOW;
  const lhAttr = box.querySelector("pre");
  const lh = (lhAttr && parseFloat(getComputedStyle(lhAttr).lineHeight)) || 18.75;
  const anchor = wasAtTop ? undefined : Math.round(keepTop / lh);
  box.innerHTML = (running ? "" : '<div class="runlog-done">✓ 任务已结束，下面是它的完整输出（跑新任务时会被替换）</div>') +
    '<div class="runlog-hint">↓ 最新在上；要看更早的日志请往下滚' +
    (RUNLOG_FOLLOW ? "" :
      '<button class="mini" type="button" style="margin-left:8px" ' +
      'onclick="scrolledToTop()">↑ 回到最新（已暂停跟随）</button>') +
    "</div>" +
    "<pre>" + (arr.length ? esc(arr.join("\n")) : "（日志还没写出内容）") + "</pre>";
  box.scrollTop = wasAtTop ? 0 : (anchor !== undefined ? anchor * lh : keepTop);
}

function renderRunLog(state) {
  const box = el("runlog"), meta = el("runlog-meta");
  if (!box) return;
  const jobs = (state && state.jobs) || [];
  // T5：合并模式下不走单账号那套重建（它会整块覆盖 runlog 的 innerHTML）。
  // 页面刚打开 / SSE 还没推过任何行时，用各任务 tail **初始化一次**合并流，
  // 避免合并流空白；之后一律由 SSE 增量 appendLogLines 喂，不重复。
  // ⚠ 两种模式都要渲染过滤下拉（原来只在 merged 下 → single 模式下拉空白）
  renderLogFilter();
  if (LOG_MODE === "merged") {
    if (!LOG_MERGED.length) {
      for (const j of jobs) {
        for (const ln of (j.tail || [])) {
          LOG_MERGED.push({ seq: ++LOG_SEQ, label: j.label,
                            kind: j.kind || "study", text: ln });
        }
      }
    }
    renderLogBox();
    return;
  }
  if (!jobs.length) {
    box.innerHTML = '<div class="empty">当前没有运行中的任务（刷课 / 做练习 / 刷新节列表的实时输出会显示在这里）。</div>';
    if (meta) meta.textContent = "";
    return;
  }
  // 优先看**本账号正在跑**的；没有在跑的，就回退到本账号**刚结束**的那条
  // （2026-11-03 用户要求：跑完了还能回看日志）。`alive===false` 是后端留的尾巴。
  const cur = pickLogJob(jobs, (LOG_MODE === "single" && LOG_FILTER)
                                 ? LOG_FILTER : state.label);
  const running = cur.alive !== false;
  // 记下任务信息，供 SSE 增量渲染用（键 `label|kind`，同账号两任务不混）
  const curKey = logKey(cur.label, cur.kind);
  // ⚠ **换任务了就清缓存**（2026-11-07 用户实拍「日志里面有错」）：
  // 同一账号同一 kind 重起任务时 key 不变，但日志是**新文件**。
  // 不比对就会把上一轮的输出（含崩溃 traceback）一直留在里面。
  // `job-ended` 事件已负责清一次；这里用 `since` + `log_name` 再兜一层 ——
  // 用户在这期间刷新页面 / SSE 丢事件时，也不会看到两轮混在一起的日志。
  const prevJob = LOG_JOBS.get(curKey);
  if (prevJob && (prevJob.since !== cur.since
                  || prevJob.log_name !== cur.log_name)) {
    LOG_LINES.delete(curKey);
  }
  LOG_JOBS.set(curKey, cur);
  // **兜底重建**：本地没有这个任务的日志行（SSE 还没推过、或页面刚打开）→
  // 用 state 里的 tail 初始化一次。之后由 SSE 增量追加。
  if (!LOG_LINES.has(curKey) && (cur.tail || []).length) {
    LOG_LINES.set(curKey, (cur.tail || []).slice().reverse());
  }
  if (meta) meta.innerHTML = logMetaHtml(cur, running);
  // ---- 日志**倒序显示：最新那行永远在最上面**（2026-11-04 用户明确要求）----
  //
  // 用户原话：「日志没有把最新的那一每次显示在上面，如果我要看以往日志，我可以鼠标往上滚」。
  //
  // 之前的写法是正序 + 试图「自动滚到底部」，方向搞反了：
  // ① 正序时最新行在最下面，容器一限高就必须滚到底才看得见；
  // ② 而每 4 秒整块重绘 `innerHTML` 会把滚动位置重置，于是每 4 秒跳一次；
  // ③ 就算记忆滚动位置，用户想「一眼看到最新」也得先把滚动条拖到底。
  //
  // 现在：**把 tail 倒过来渲染**（最新在最上）+ 重绘后 `scrollTop = 0`。
  //
  // ## ⚠ 翻历史时**不许被新日志挤走**（2026-11-07 用户第二次反馈同一件事）
  //
  // 只记 `scrollTop` 是不够的：新行是插在**顶部**的，会让内容整体下移一行，
  // 而 `scrollTop` 是像素偏移 —— 于是你正看着第 100 行，新来一行就变成在看第 99 行，
  // 每 30 秒（tick 心跳）滑一次，根本没法读历史。
  //
  // 所以记的是**锚点行号**（`ANCHOR`：视口顶部那行在数组里的索引），
  // 重绘后按行号回滚。行高固定（`line-height:1.5`），按索引滚比按像素稳。
  // 同时：一旦用户往下滚离开顶部，就**暂停自动跟随**，并给一个"回到最新"的按钮 ——
  // 这期间新日志照收，只是不再抢滚动位置（L2）。
  const keepTop = box.scrollTop;
  const wasAtTop = keepTop < 24 && RUNLOG_FOLLOW;
  if (!wasAtTop && LOG_ANCHOR.get(curKey) === undefined) {
    // 用户离开顶部的那一刻，记下锚点
    LOG_ANCHOR.set(curKey, RUNLOG_ANCHOR_LINE);
  }

  const tail = (cur.tail || []);
  // 倒序：最后一行（最新）放最前面
  const shown = tail.slice().reverse();
  // 用 `LOG_LINES` 里的**累计行**（SSE 推来的增量已合并进去），
  // 而不是只有 tail 的最后 12 行 —— 否则轮询会把 SSE 已收到的更长历史覆盖掉。
  const merged = LOG_LINES.get(curKey);
  const lines = (merged && merged.length >= shown.length) ? merged : shown;
  const anchor = LOG_ANCHOR.get(curKey);
  box.innerHTML = (running ? "" : '<div class="runlog-done">✓ 任务已结束，下面是它的完整输出（跑新任务时会被替换）</div>') +
    '<div class="runlog-hint">↓ 最新在上；要看更早的日志请往下滚' +
    (anchor === undefined ? "" :
      '<button class="mini" type="button" style="margin-left:8px" ' +
      'onclick="scrolledToTop()">↑ 回到最新（已暂停跟随）</button>') +
    "</div>" +
    "<pre>" + (lines.length ? esc(lines.join("\n")) : "（日志还没写出内容）") + "</pre>";
  // 其他还在跑的任务
  const others = jobs.filter((j) => j !== cur && j.alive);
  if (others.length) {
    box.innerHTML += '<div class="muted" style="margin-top:4px">还有其他任务在跑：' +
      esc(others.map((j) => j.label + "·" + (j.kind || "")).join("、")) +
      "（点对应账号行可看它的日志）</div>";
  }

  // 贴顶 = 跟随最新 → 重绘后回到顶部（天然跟最新）
  // 滚下去了 → 按**锚点行号**回滚，而不是按像素（新行插在顶部，像素会漂）
  if (wasAtTop) {
    box.scrollTop = 0;
    LOG_ANCHOR.delete(curKey);
  } else if (anchor !== undefined) {
    // 每行行高 = 字号 × line-height；用实测行高更稳
    const lh = parseFloat(getComputedStyle(box.querySelector("pre")).lineHeight) || 18.75;
    box.scrollTop = anchor * lh;
    RUNLOG_ANCHOR_LINE = Math.round(box.scrollTop / lh);
  } else {
    box.scrollTop = keepTop;
  }
}

// 「回到最新」：清掉锚点、恢复跟随，并立刻滚回顶部
function scrolledToTop() {
  RUNLOG_FOLLOW = true;
  LOG_ANCHOR.clear();
  const box = el("runlog");
  if (box) box.scrollTop = 0;
  renderLogBox();
}

// 账号切换器：缓存账号列表，供弹层过滤用
let ASW_LIST = [];

function renderAccountsSelect(state) {
  ASW_LIST = state.accounts || [];
  const cur = ASW_LIST.find((a) => a.label === state.label) || null;
  const nameEl = el("asw-name");
  if (nameEl) nameEl.textContent = cur ? (cur.display || cur.label) : "—";
  const btn = el("asw-btn");
  if (btn) btn.title = "当前：" + (cur ? (cur.display || cur.label) : "—") + "（可搜索切换）";
  // 弹层开着时同步刷新列表（轮询会更新卡片状态）
  if (!el("asw-pop") || !el("asw-pop").hidden) renderAswList();
}

function toggleAsw() {
  const pop = el("asw-pop");
  const btn = el("asw-btn");
  if (!pop || !btn) return;
  const willOpen = pop.hidden;
  if (willOpen) {
    // 用 fixed + 按钮的视口坐标定位：不受 header(sticky) 的层叠上下文影响，
    // 也不会被祖先的 overflow 裁掉（用户反馈过"看不到效果"）。
    const r = btn.getBoundingClientRect();
    const w = Math.max(230, Math.round(r.width));
    pop.style.position = "fixed";
    pop.style.width = w + "px";
    pop.style.left = Math.max(8, Math.round(r.left)) + "px";
    pop.style.top = Math.round(r.bottom + 6) + "px";
  }
  pop.hidden = !willOpen;
  btn.setAttribute("aria-expanded", willOpen ? "true" : "false");
  if (willOpen) {
    ASW_OPENED_AT = Date.now();
    const q = el("asw-q");
    if (q) { q.value = ""; q.focus(); }
    renderAswList();
  }
}

function closeAsw() {
  const pop = el("asw-pop");
  if (pop) pop.hidden = true;
  const btn = el("asw-btn");
  if (btn) btn.setAttribute("aria-expanded", "false");
}

function renderAswList() {
  const box = el("asw-list");
  if (!box) return;
  const q = ((el("asw-q") || {}).value || "").trim().toLowerCase();
  const rows = ASW_LIST.filter((a) => {
    if (!q) return true;
    return (a.label || "").toLowerCase().includes(q)
      || String(a.display || "").toLowerCase().includes(q);
  });
  if (!rows.length) {
    box.innerHTML = '<div class="asw-empty">没有匹配的账号</div>';
    return;
  }
  box.innerHTML = rows.map((a) => {
    const cur = a.label === LABEL ? " cur" : "";
    return '<button type="button" class="asw-item' + cur + '" role="option"'
      + ' aria-selected="' + (cur ? "true" : "false") + '"'
      + ' onclick="pickFromAsw(\'' + esc(a.label) + '\')">'
      + '<span class="asw-name">' + esc(a.display || a.label) + "</span>"
      + '<span class="asw-label">' + esc(a.label) + "</span></button>";
  }).join("");
}

function pickFromAsw(label) {
  closeAsw();
  pick(label);
}

async function loadAi() {
  // 只拉 AI 配置、只重画 #ai：不碰 .tabs/.tabpane，所以切走的标签页不会被弹回来，
  // 也不会打断正在填的账号表单。
  try {
    const r = await fetch("/api/ai");
    const data = await r.json();
    if (data && data.ok !== false) renderAi({ ai: data });
  } catch (e) { /* 轮询会兜底，这里静默 */ }
}

async function load() {
  try {
    // 带上当前选的课程 value：缓存按课分开存（2026-11-03）
    const q = "/api/state?label=" + encodeURIComponent(LABEL) +
      (COURSE ? "&course=" + encodeURIComponent(COURSE) : "");
    let r = await fetch(q);
    // 选中的账号被删掉 / 改了代号：后端会 400。此时回落到第一个账号，
    // 不能一直报“连接中断”——那看起来像面板坏了。
    if (!r.ok && LABEL) {
      LABEL = "";
      r = await fetch("/api/state");
    }
    const state = await r.json();
    STATE = state;
    LABEL = state.label || "";
    readFilter();                 // 工具栏是静态的，每次重绘前把筛选条件读回来
    renderCourseSelect(state);
    renderAccountsSelect(state);
    renderAccounts(state);
    // 有悬停预览时保持预览（否则 4 秒轮询会把右列弹回选中账号，鼠标还停在行上却跳走）
    if (HOVER_LABEL && (state.cards || []).some((c) => c.label === HOVER_LABEL)) {
      renderBrowserFor(state, HOVER_LABEL);
      renderAcctSide(state, HOVER_LABEL);
    } else {
      HOVER_LABEL = "";
      renderBrowserFor(state, state.label);
      renderAcctSide(state);
    }
    renderAi(state);
    renderBrowserBatch();          // 卡片内批量：选中数/按钮可用性跟着轮询刷新
    renderSections(state);
    renderWork(state);
    renderRunLog(state);
    renderOps(state);
    el("clock").textContent = new Date().toLocaleTimeString("zh-CN", { hour12: false }) +
      " · 日志实时推送 · 状态每 " + Math.round(POLL_MS / 1000) + " 秒刷新";
  } catch (e) {
    el("clock").textContent = "连接中断：" + e.message;
  }
}

// details 的 toggle 不冒泡，用捕获阶段统一记一次：轮询重绘后才能原样还原折叠状态
el("sections").addEventListener("toggle", (e) => {
  const d = e.target.closest("details[data-blk]");
  if (d) SEC_OPEN[d.dataset.blk] = d.open;
}, true);
// 点弹层外面 / 按 Esc 关闭账号切换器
// ⚠ 忽略「打开它的那次点击」：onclick 先执行、同一事件继续冒泡到 document，
// 若不加这个判断，会出现"点开就立刻关"的假象（看起来像没反应）。
let ASW_OPENED_AT = 0;
document.addEventListener("click", (e) => {
  if (Date.now() - ASW_OPENED_AT < 200) return;
  const box = el("asw");
  if (box && !box.contains(e.target)) closeAsw();
});
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") closeAsw();
});

// ---------------------------------------------------------------- 账号表：事件绑定
// 全部用**事件委托**挂在 #accounts 上：表格每 4 秒整块重绘，直接绑到行/按钮上会随重绘丢失。
// ⚠ 行点击也走这里（不在 <tr> 上写 onclick）——否则行内复选框的点击会先冒泡到 <tr>
//    触发"切账号"，或者为了挡它而在 <td> 上加 stopPropagation，反过来把这里的委托也挡掉。
el("accounts").addEventListener("click", (e) => {
  const all = e.target.closest("#acct-all");
  if (all) {                                     // 全选 / 全不选（只影响"当前可见"）
    const shown = visibleCards(STATE || {});
    if (all.checked) shown.forEach((c) => SEL.add(c.label));
    else shown.forEach((c) => SEL.delete(c.label));
    renderAccounts(STATE || {});
    renderBrowserBatch();      // 右侧按钮文案/可用性跟着变（2026-11-24 同上）
    return;
  }
  const cb = e.target.closest(".acct-pick");
  if (cb) {                                      // 单行勾选
    const lab = cb.dataset.label;
    if (cb.checked) SEL.add(lab); else SEL.delete(lab);
    renderBatchBar(visibleCards(STATE || {}));
    // ⚠ 2026-11-24：右侧「浏览器与会话」卡片也要跟着刷新。
    // 之前只调了 `renderBatchBar`（表格上方那排），右侧 `#btn-bstart` 的文案
    // 就一直是「启动并登录」—— 用户勾了 2 个仍看到旧文字，以为改动没生效。
    renderBrowserBatch();
    const all2 = el("acct-all");
    const shown = visibleCards(STATE || {});
    if (all2) all2.checked = shown.length > 0 && shown.every((c) => SEL.has(c.label));
    return;
  }
  if (e.target.closest("button")) return;        // 行内按钮（学习/停止/✎/删除…）自己处理
  const tr = e.target.closest("tr[data-label]");
  if (tr) pick(tr.dataset.label);                // 点行的空白处 = 切换账号
});
// 悬停某行 → 右列详情跟着变；移开 → 回到选中账号（用户 2026-11-02 要求）。
// 用事件委托挂在 #accounts 上：表格每 4 秒整块重绘，直接绑行会随重绘丢失。
el("accounts").addEventListener("mouseover", (e) => {
  const tr = e.target.closest("tr[data-label]");
  if (tr) hoverAcctSide(tr.dataset.label);
});
el("accounts").addEventListener("mouseout", (e) => {
  const tr = e.target.closest("tr[data-label]");
  if (!tr) return;
  // 移到行内子元素不算离开：只有真正离开这一行才回落到选中账号
  const to = e.relatedTarget;
  if (to && tr.contains(to)) return;
  hoverAcctSide("");
});

// 工具栏（静态 DOM，不随轮询重绘，所以搜索框不会掉焦点）
el("acct-q").addEventListener("input", () => { readFilter(); renderAccounts(STATE || {}); });
for (const id of ["acct-status", "acct-port", "acct-cred"]) {
  el(id).addEventListener("change", () => { readFilter(); renderAccounts(STATE || {}); });
}

// 轮询间隔可配（面板设置里改，默认 4 秒）。改完要重建定时器才生效。
let POLL_MS = 4000;
let POLL_TIMER = null;
function setPoll(ms) {
  POLL_MS = Math.max(1, Math.min(60, Number(ms) || 4)) * 1000;
  if (POLL_TIMER) clearInterval(POLL_TIMER);
  POLL_TIMER = setInterval(load, POLL_MS);
  const c = el("clock");
  if (c) c.textContent = c.textContent.replace(/每 \d+ 秒刷新/,
    "每 " + (POLL_MS / 1000) + " 秒刷新");
}

// 面板设置：热重载开关 + 刷新间隔（2026-11-03 用户要求放到页面上）
async function loadPanelSettings() {
  try {
    const r = await fetch("/api/panel/settings");
    const d = await r.json();
    const s = (d && d.settings) || {};
    const rel = el("f-reload"), poll = el("f-poll");
    const conc = el("f-concurrency"), jit = el("f-jitter");
    const fleet = el("f-fleet"), perrun = el("f-perrun");
    const autosubmit = el("f-autosubmit");
    if (rel) rel.checked = s.reload !== false;
    if (poll) poll.value = s.poll_seconds || 4;
    if (conc) conc.value = s.max_concurrency || 2;
    if (jit) jit.value = (s.start_jitter === 0) ? 0 : (s.start_jitter || 30);
    if (fleet) fleet.value = s.fleet_daily_minutes || 0;
    if (perrun) perrun.value = s.sections_per_run || 3;
    // ⚠ 默认关（`s.auto_submit` 为 undefined 时 !!undefined = false，安全）
    if (autosubmit) autosubmit.checked = !!s.auto_submit;
    if (s.poll_seconds && s.poll_seconds * 1000 !== POLL_MS) {
      setPoll(s.poll_seconds);
    }
  } catch (e) { /* 读不到就用默认值 */ }
}

async function savePanelSettings() {
  const rel = el("f-reload"), poll = el("f-poll");
  const conc = el("f-concurrency"), jit = el("f-jitter");
  const fleet = el("f-fleet"), perrun = el("f-perrun");
  const autosubmit = el("f-autosubmit");
  const body = {
    reload: !!(rel && rel.checked),
    auto_submit: !!(autosubmit && autosubmit.checked),
    poll_seconds: Math.max(1, Math.min(60, Number(poll && poll.value) || 4)),
    // 1~20：**不许 0**（0 会被读成"不限"，而这一项的意思正是"限几个"）
    max_concurrency: Math.max(1, Math.min(20, Number(conc && conc.value) || 2)),
    // 0~120：0 = 不错峰（允许）
    start_jitter: Math.max(0, Math.min(120, Number(jit && jit.value) || 0)),
    // 1~12：**不许 0**（0 节 = 点了不跑，属误操作）
    sections_per_run: Math.max(1, Math.min(12, Number(perrun && perrun.value) || 3)),
    // 0~1440：**这里 0 确实是不限**（与上面那一项相反）
    fleet_daily_minutes: Math.max(0, Math.min(1440, Number(fleet && fleet.value) || 0)),
  };
  try {
    const r = await fetch("/api/panel/settings", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body)});
    const d = await r.json();
    if (d && d.ok) {
      setPoll(body.poll_seconds);
      // **用后端回包里的真实值回填控件**（2026-11-07）：
      // 原来只 `toast` 不刷控件 → 若后端把值钳过（或白名单漏键导致没存），
      // 界面仍显示用户输入的值，而后端是另一个值，用户完全看不出来。
      // （「改成 5 提示已保存、实际还是 2」就是这么发生的。）
      const s = (d.settings) || {};
      if (autosubmit) autosubmit.checked = !!s.auto_submit;
      if (perrun) perrun.value = s.sections_per_run || 3;
      if (conc) conc.value = s.max_concurrency || 2;
      if (jit) jit.value = (s.start_jitter === 0) ? 0 : (s.start_jitter || 30);
      if (fleet) fleet.value = s.fleet_daily_minutes || 0;
      toast(d.message || "已保存");
      load();                                  // 让 /api/state 里的 sections_per_run 也跟上
    } else {
      toast((d && d.error) || "保存失败");
    }
  } catch (e) { toast("保存失败：" + e.message); }
}

// ---------------------------------------------------------------- SSE 订阅
//
// 2026-11-04 用户：「日志为何要4秒一刷新呢？只要有就更新不是更好吗」
//
// 订阅 `/api/events`：日志一写就推过来，前端**增量追加**（不再整块重绘，
// 整块重绘正是滚动跳动的根源）。
//
// `/api/state` 的 4 秒轮询**保留** —— 进度条、账号状态、课程进度仍需要它；
// 只是日志不再依赖它。
let EVT = null;
function connectEvents() {
  if (EVT) { try { EVT.close(); } catch (e) { /* 忽略 */ } }
  try {
    EVT = new EventSource("/api/events");
  } catch (e) {
    return;                       // 浏览器不支持 SSE：退回轮询（页面仍可用）
  }
  EVT.addEventListener("log", (ev) => {
    let d;
    try { d = JSON.parse(ev.data); } catch (e) { return; }
    if (!d || !d.label) return;
    // ⚠ 带上 kind：后端按 `label|kind` 分流，前端不传就会把
    // 同账号的 study 与 sections 日志混到一条里（2026-11-05 复核修）
    appendLogLines(d.label, d.kind || "study", d.text || "");
  });
  EVT.addEventListener("job-ended", (ev) => {
    // 任务结束：**先把这条任务的日志缓存清掉**，再拉整体状态。
    //
    // ⚠ 为什么必须清（2026-11-07 用户实拍）：
    // `LOG_LINES` 是按 `label|kind` 缓存、**只增不清**。同一个账号重起任务时
    // key 不变（`label|study`），于是**上一次的日志（包括崩溃的 traceback）
    // 会留在数组里**，和新任务的输出拼在一起。
    // 用户看到的现象：明明这次两个任务都在正常播（日志里 `progress` 在涨），
    // 界面上却还挂着上一轮的 `UnboundLocalError` —— 像是"又崩了"。
    // 后端早就为换文件推 `job-ended`（见 `_watch_logs_loop`），前端只是没接住。
    let d = {};
    try { d = JSON.parse(ev.data || "{}"); } catch (e) { /* 旧版本无 payload，全清 */ }
    if (d && d.label) {
      LOG_LINES.delete(logKey(d.label, d.kind || "study"));
      LOG_JOBS.delete(logKey(d.label, d.kind || "study"));
    } else {
      LOG_LINES.clear();
      LOG_JOBS.clear();
    }
    load();
  });
  EVT.onerror = () => {
    // 断线：EventSource 会自己重连；这里只在完全关闭时才提示
    if (EVT && EVT.readyState === EventSource.CLOSED) {
      el("clock").textContent = "实时推送已断开，正在重连…";
    }
  };
}

setPoll(4000);
loadPanelSettings();
connectEvents();
// 日志滚动监听（2026-11-07）：决定"是否还在跟随最新"
//
// 用户往下滚离开顶部（>40px）→ **停止跟随**，记下当前行号；
// 滚回顶部 → 恢复跟随。`scrollHeight` 不够一屏时（日志很短）不触发，
// 那时本来就全在视野里，无需跟随。
el("runlog").addEventListener("scroll", () => {
  const box = el("runlog");
  if (!box) return;
  const atTop = box.scrollTop < 40;
  if (atTop) {
    if (!RUNLOG_FOLLOW) {                 // 用户自己滚回顶部 → 恢复跟随
      RUNLOG_FOLLOW = true;
      LOG_ANCHOR.clear();
    }
    RUNLOG_ANCHOR_LINE = 0;
    return;
  }
  RUNLOG_FOLLOW = false;                  // 离开顶部 = 在看历史
  const pre = box.querySelector("pre");
  const lh = (pre && parseFloat(getComputedStyle(pre).lineHeight)) || 18.75;
  RUNLOG_ANCHOR_LINE = Math.round(box.scrollTop / lh);
});
load();
</script>
</body>
</html>
"""
