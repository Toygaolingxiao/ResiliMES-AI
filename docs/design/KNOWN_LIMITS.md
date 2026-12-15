# 既知の制限 — import プレビューと style-budget ラチェット

> 状態（2026-12-15）：本書は履歴記録であり、結論は書き換えていない。行番号・件数は下記の再アンカー基準（main `f9da1e28`、2026-12-05）時点の実測で、2026-12-15 時点では再測定していない。引用する場合は現行コードで再確認すること。後続処置として、style-budget カウンタの大文字 CSS 表記（候補 21）は PR #213 で修正・マージ済みで、§2.1 の取消線項目に反映されている。本書は引き続き `docs/design/GUARD_CHECKLIST.json` の `doc_headings` に未登録である。

## この文書について

2026-12-04 にクローズされた PR #151（import ragged 行 + ISO 表頭） と PR #152（候補 18：ベースラインのドリフト検出と spacing カウンタの網羅性強化） はいずれも未マージのまま、内容が Toygaolingxiao 側の Cursor Agent によって移植された（#151 → #157、コミット `e02a9fb0`、マージ `fb8cbc07`。#152 → #158、コミット `673fb17a`–`d4001855`、マージ `d1d5123`）。移植版の PR 正文は 2–3 行で、元の PR 正文にあった §5（既知の制限・残余リスク）は持ち込まれなかった。本書は、そのうち**倉内から完全に失われた項目**を復帰させるための文書である。**何も revert しない。何も「修正」しない。** 書かれているのは現行 main の挙動と、その挙動を変えずに残す判断の記録である。

- 数量の訂正：#151 §5 は 8 項（再ローカライズ 1 項 + 残留 7 項）あり、そのうち明示の "Known residual" 注釈として倉内に残っているのは 1 項のみ（2 行誤読の注釈、`import.js:283-287`）。残る 7 項は本書 §1 に復帰した。なお、`hasHeaderRow` の規則注釈（`import.js:269-282`）は第 3・8 項の裏にある規則自体を文書化しているが、残留としての明示はない。移植時に `test_import_page.py` から "Disclosed limitation" 注釈も削除されている。#152 §5 は一部がコード内の docstring に生き残っている（梯子 pin の「drift detection, not a lock」文言は `tests/test_style_budget.py:80`、多行宣言の制限は `resilimes/design/violations.py:41-57` の注釈、`theme-colors.js` の内容は候補 21 でピン固定済み（§2.2））。本書 §2 は、そうした生き残りも含め、§5 の残余リスク一覧を一箇所に集約したものである。生き残りのアンカーは各項に付記した。

- 再アンカー基準：main `f9da1e28`（PR #163 合入後、2026-12-05）。以下の引用ファイル名・行番号はすべてこのコミットで実測したものである。行番号がずれるのは #153–#159 の UI シェル再編などによる。内容の真偽はコードとテストが決める。本書はその索引である。
- 出典：PR #151 正文「未検証の項目」節、PR #152 正文「残余风险」節、2026-12-05 AM 紅隊審査 §3。
- 未登録の注意：本書は `docs/design/GUARD_CHECKLIST.json` の `doc_headings` に**登録していない**。PR #162 が同じファイルを改変中（tests 31→33、doc_headings 7→8）のため、衝突を避けた。#162 合入後に 1 見出し分の登録を追加してよい。

## 1. import プレビューのヒューリスティック（#151 由来）

対象コード：`resilimes/demo/static/product/import/import.js`。以下 8 項のうち、コード内のコメントに残っているのは第 2 項のみである。いずれも fail-safe 方向の残留である（行が無言で消えることはない）。

1. **`renderContents` の言語切替時再ローカライズに自動テストがない。** `generatedFrom` 以後の列名の再ローカライズは、製品レビューが `/tmp` の DOM スタブで検証済み（ja→zh→en）だが、自動テストはなく、真機ブラウザでの目視も未実施。
2. **2 行しかない無表頭ファイルで 2 行目に値がある場合、先頭行が表頭と読まれて消える。** 例：`LOT-001,T1,OK` over `LOT-002,T1,7`。2 行では二つの読みを区別する信号がない。`import.js:283-287` のコメントに記載あり。表の下の注記が誤読を可視化する。
3. **列名がタイムスタンプの透視表は、データと読まれる。** 先頭行が `2026-12-01T09:00:00,…`、データ行が数字の表は、修正前は表頭、修正後はデータと読まれる。行は失われない。`hasHeaderRow`（`import.js:305`）が値セル（`isValueCell`、`:299`）を表頭から拒否するため。
4. **ゼロ埋めでない年月日は ISO 拼写として認めない。** `2026-1-5T09:00:00` は `ISO_DATETIME`（`import.js:288`、`\d{4}-\d{2}-\d{2}` 固定）に合わず、テキスト扱いになる。
5. **`columnsTotal` はファイル全体の最幅行で決まる。** `tableFromCsvRows`（`import.js:333-361`）は表示窓（先頭 100 行）ではなく全行で最大列数を取る。表示行がすべて狭い場合、注記の数字と見た目が一致しない。表頭が最幅の場合も注記が出る。
6. **空行の扱いは半分だけ直っている。** 完全に空の行（parse 後 `[""]`）は `parseContents`（`import.js:389-390`）で除去され、列数に数えない。しかし全空カンマ行（`,,,` など）は長さ > 1 の行として残り、最幅列数を押し上げる。注記の数字を偽造しうる。（原文は「空行も列数に数える」とするが、現行コードでは完全な空行は除去される。本項はその訂正を含む記述である。）
7. **ragged 表の `headerNote` は字面が正確でない場合がある。** `headerNote`（`import.js:363`）は `hasHeader === true` なら一律「先頭行を列名として使用しています。」（`i18n.json:3615`、日本語値）を返す。番号で生成された列名（`generatedFrom` 以降）が混ざる表でも同じ文言になる。
8. **純日付だけの列を持つ真の表頭は、従来どおりデータと誤読される。** 時刻なしの日付は値として数えない（`isValueCell` の定義。`import.js:299`）。`date,status` + 純日付データ行の表はデータと読まれ、列名は番号になる。行は失われない。

## 2. style-budget ラチェット（#152 由来）

対象コード：`resilimes/design/violations.py`、テスト `tests/test_style_budget.py`・`tests/test_guard_checklist.py`、基線 `docs/design/VIOLATION_BUDGET_BASELINE.json`、予算 `docs/design/VIOLATION_BUDGET.json`。

### 2.1 ラチェットはドリフト検出であり、ロックではない

以下は本書の執筆時点の main でも緑のまま通る。したがって「予算が上がっていないこと」の保証は、最終的に diff の人工レビューに頼る。**「棘輪は鎖である」と読んではならない。**

- 同じ PR で予算 + 基線 + ピン定数（`BASELINE_SHA256`）を同時に更新する操作。正当な再基線と迂回のバイト列は同一である（2026-12-05 AM 紅隊実証 P3：`test_style_budget` + `test_guard_checklist` 18/18 緑）。以下「M5b」とはこの迂回を指す。
- pin テストの削除 + GUARD 登記削除、または関数名を残して本体を空にする操作。GUARD は名前のみ確認する（`_def_names` はトップレベル関数名だけを見る）。2026-12-05 AM 紅隊実証：本体を空にする掏空（P4a）は 18/18 緑、テスト削除 + 登記削除（P4b）は 17/17 緑。
- **梯子 pin の同 PR 敗北**（紅隊実証 B5v2。「B5v2」は同審査での実証ラベル）：`_ALLOWED_SPACE` 等の集合を広げ、pin テストも同じ PR で更新すれば全緑（`padding: 20px` が無言で不計測のまま通る）。梯子 pin も M5b と同型の漂移検出であり、ロックではない。なお、この「drift detection, not a lock」の文言自体は `tests/test_style_budget.py:80` の docstring に生き残っている。生き残っていないのは、`padding: 20px` の具体例と "B5v2" の実証記録である。
- `load_baseline` / `load_budget` の改竄、`count_violations` の返り値の改竄。
- 多行宣言（`padding:\n10px`）、多行 `rgba()` / `font-size` / 跨行 `@media` による逃げ道（行単位スキャンの既知の制限。`violations.py:41-57` の注釈と `count_spacing_line` の docstring に記録済み）。**多行コメントは逃げ道ではない**：先行行で開いたコメントは剥離されないため、コメント内の宣言は数えられてしまう（false positive）のであって、隠蔽にはならない。
- ~~`_TOKEN_DEF` の行全体スキップによる hex の隠蔽~~：候補 21 R1 で修正済み。免除は token 定義の宣言セグメントのみ（`count_color_line`）で、`--x: #fff; color: #f00;` の後半は数えられる。修正前後で計数値は不変（css_hex 13、css_rgba 14）。
- インライン `<style>` / `style="..."` 属性。製品 HTML（`resilimes/demo/static` 配下、10 ファイル固定）には存在せず、候補 21 / R7 で `test_product_html_has_no_inline_styles` が禁止を固定した（コメント剥離は abrupt closing の穴になるため行わず、コメント内の言及も失敗する fail-closed。新規ページは同 PR でリスト登録が必要。`srcdoc` 属性やインライン script 経由は対象外の残余）。ただし `docs/deck/index.html` には `<style>` 1 件 + `style="..."` 133 行・319 属性あり、うち 285 個の ladder 外 px 値、65 属性が ladder 外 spacing、207 属性が `font-size` を含む。将来のルールは `docs/` の扱いを決める必要がある。
- **JS 側のインラインスタイルの担体**：`resilimes/demo/static/workshop/overview/overview.js:76` の汎用 `el()` が `setAttribute("style", value)` を含み、同ファイルには `style:` の呼出が 20 件ある（19 件はテンプレートリテラル、1 件は通常文字列 `"width:100%"`（`:777`）による実行時インラインスタイル。例 `:154, :170, :338, :496`）。製品 HTML の禁止だけではこの担体は覆えないため、候補 21 / R7 で `test_overview_inline_style_carrier_is_pinned` が字面どおりの `setAttribute("style", ...)`（NS 変種・大文字・バッククォート含む）の担体をこの 1 ファイルに固定し、`style:` 呼出（引用符キー・大文字キー含む）を 20 件以下にラチェット固定した（増やす場合は同 PR で理由を明示してピンを上げる。ピンは字面件数の天井であり実行時個数ではない）。`workshop/console/console.js:1525` の `innerHTML` テンプレート内の `style="width:..."` 1 件を含む JS 文字列内の `style=` は `test_js_inline_style_carriers_are_pinned` がファイル別に固定し、`<style>` リテラルと cssText/setProperty/createElement('style') 系は 0 件に固定、static 配下の symlink も禁止した。文字列連結（`"sty"+"le"`）・短縮プロパティ・ヘルパー化による増量は字面走査の残余である。実行時の `node.style.*` 代入は禁止対象外のままである（実測 4 ファイル 87 件：console.js 67、timeline.js 16、boot.js 2、quality.js 2。幾何だけでなく色の代入も含む。例 timeline.js:171 `swatch.style.background`、:177 `late.style.color`）。`resilimes/demo/static/workshop/console/console.js` にも `node.style.*` の呼出がある（例 `:144-145` の tooltip 位置、`:889-891, :940-941` の gantt bar 位置、`:983-984` の track 幅）。
- ~~大文字のプロパティ／単位（`PADDING: 99px`／`99PX`）~~：候補 21 で修正済み（`_SPACE`／`_PX_VALUE`／`_FONT`／`_BP`／`_RGBA` の5パターンに `re.IGNORECASE | re.ASCII`、同一行・非エスケープの ASCII 大小文字違いのみ。計数値は修正前後で不変：css_hex 13、css_rgba 14、js_hex 70、js_rgba 1、spacing 185、font 35、bp 2）。残余（未修正）：CSS エスケープ（`p\61 dding:99px`、`99p\78`）、指数表記（`99e0px` は過少、`1.6e1px` は過大）、カスタムプロパティ＋`var()` 迂回（`--grid-gap: 99px` を定義し `var()` で使う）、他単位（em/rem/pt 等）、`font:` 簡略形、`@media` 範囲構文、文字列内のコメント開始子（`content:'/*'` で実宣言が消える）、JS 側スタイル設定。

### 2.2 ファイルセット固定の残余

- `static/design/` のファイル一覧に加え、手書きファイル `theme-colors.js`（`resilimes/demo/static/design/theme-colors.js`、65 行）の**内容**も候補 21 で SHA-256 ピン固定した（`tests/test_style_budget.py` の `THEME_COLORS_SHA256`）。同ファイルへの hex リテラル追加はピンの不一致で失敗する。残余：同じ PR でピン定数も更新する操作は人手レビュー依存（漂移検出であってロックではない）。ピン・テスト単独の削除は GUARD 登記の欠落で失敗するが、関数＋登記＋floor を同時に落とす、または本体を空洞化する操作は人手レビュー依存。なお `tokens.css` / `tokens.js` は生成器の厳密比較テストがあり、生成ファイルを直接変更すれば失敗する。ただし `tokens.json` の値を変えて regen すれば生成器テストも通る——生成器比較は値の固定ではない。
- **守衛ファイル自体の削除**：候補 21 / R9b で、`tests/test_guard_checklist.py` の存在を別ファイル（`tests/test_style_budget.py` の `test_guard_checklist_file_exists`）で断言するようになった。同ファイル単独の削除は失敗する。残余：両ファイルを同時に削除する、`test_guard_checklist.py` の本体を空洞化する（存在性断言は空ファイルでも通る）、または収集設定で両ファイルを除外する操作は人手レビュー依存であり、総収集数の固定は依然ない。
- 大文字の拡張子（`design/evil.CSS`）は計数のみをすり抜ける（`rglob("*.css")` は大文字小文字を区別する）。ファイル名検査はすり抜けない——H-1/H-2 修正後の再帰清单に現れるため、ファイルセット・テストが失敗する。`design/` の外の大文字 `.CSS` ファイルは引き続き両方をすり抜ける（冷門。HTML 側の `<link>` 追加が必要）。

### 2.3 閉じた清单の漏れ（候補 21 で裁定する。取り込む場合は基線の再測定が必要で、黙って加えてはならない）

spacing 基線 185 は現行定義（padding/margin/gap/inset + 裸オフセット）の下では成立するが、「等なしの閉じた清单」という偏移カバレッジの主張は以下の実例で崩れる。以下は**計上対象 CSS ファイル**（`resilimes/design/violations.py` の `_iter_css` 対象：`fab.css`、`styles.css`、`timeline.css`、`report.css`、`tokens.css`）での数えであり、ツリー全体ではない。例えば `docs/deck/index.html:116` には `vertical-align:2px` がもう 1 件あるが、計上対象外である。いずれも `_SPACE`（`violations.py:59-70`）の列挙する形式にも、除外一覧（`violations.py:41-57` の Calibre note）にもない。

- **`vertical-align`（px 値つき）4 件**：`resilimes/demo/static/fab.css:103`（2px）、`resilimes/demo/static/styles.css:614`（1px）、`resilimes/demo/static/styles.css:1094`（1px）、`resilimes/demo/static/product/timeline/timeline.css:132`（-1px）。取り込む場合は基線 185→189 の再測定が必要。
- **`border-radius`（px 値つき）19 件**：`999px` ×6（`fab.css:137, :195, :211`、`styles.css:155, :517, :991`）、`6px` ×4（`timeline.css:66, :109, :140, :200`）、`4px` ×8（`report.css:55, :73, :80, :91`、`timeline.css:59, :101, :119, :208`）、`2px` ×1（`timeline.css:130`）。#152 正文は「11 件」とするが、4px ×8 を数えていない。4px を除外する規則はどこにもない（`_ALLOWED_SPACE` は spacing 値の梯子であって、`border-radius` には適用されない）ため、本書は px 値 19 件を全数で記す。参考：px 値でないものは `0` ×28、`50%` ×7、`var(--radius)` ×8、`var(--radius-sm)` ×4。
- **`outline:` 簡略形 7 件**：`styles.css:98, :256, :529, :834, :1460`（`:1460` は `.app-nav a:focus-visible, ...` の focus ring。#152 の「6 件」は当時は正しかったが、`7bdf528`（UI シェル再編）で 1 件増えた）、`resilimes/demo/static/product/report/report.css:36, :94`。
- **休眠中の形式**（計上対象ファイルでは 0 件）：`shape-margin` / `word-spacing`、`text-indent` / `background-position` / `clip-path: inset(...)`。いずれも `_SPACE` の列挙する形式・除外一覧のいずれにもない。
- **裸の `right` / `bottom` / `left` オフセット分岐と一部の既存長形式**には、単属性の fixture がない（分岐レベルのカバーはある）。

### 2.4 プロセス上の注記

- 2026-12-04 の #152 最終ツリー全量テストは、1 件のタイミング・フレーク（`tests/test_cpsat.py::test_scale_neighborhood_keeps_the_heuristic_available`、CP-SAT LNS 2 秒制限依存）を除き緑だった。同テストは単独再実行で通過しており、再現性のある回帰ではないと判断されたが、全量を緑一色で再実行したわけではない。フレークの背景は本書の対象外だが、再発時の判断材料としてここに残す。
- 現行 main（`f9da1e28`）の GUARD floor は tests ≥ 30 / doc_headings ≥ 7（`tests/test_guard_checklist.py:30-31`）。PR #162 は自身のブランチで 33 / 8 に上げている。

## 3. 本書がしないこと

- 上記のいずれも修正しない。修正は開発キュー（候補 21：棘輪迂回加固第二輪、ほか）で一件ずつ領する。
- 候補 21 の裁決（取り込むか、明文で除外するか）を代行しない。裁決が出たら、その結果を本書に反映する。
- 本書の行番号は `f9da1e28` 時点のものである。コードが動けば行番号も動く。再アンカーするときは、数え直しではなく grep とテストで確認すること。
