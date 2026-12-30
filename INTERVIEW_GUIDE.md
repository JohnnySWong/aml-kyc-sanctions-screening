# 面试讲解稿 + 常见问题 (Interview Guide)

目标：花 30 分钟看完，能用自己的话讲。不要背，理解逻辑。
诚实原则：**说是 AI 辅助做的，你负责需求、测试案例和验证** —— 这在
FinTech 面试是加分项（会用工具 + 懂业务），装成全手写反而一问就穿。

---

## 1. 一分钟版本（英文，面试直接用）

> "While preparing for a move into AML/KYC operations, I built a small
> sanctions name-screening tool using the public OFAC SDN list — about
> 19,600 entries. It normalises names, does fuzzy matching so typos and
> name-order differences still hit, then adds corroborating identifiers:
> date of birth and nationality add points, but a *different* date of birth
> subtracts points, because that's evidence against a true match. Scores
> route to clear, review, or escalate, and every screening writes an audit
> record. The most useful thing I learned is that screening is mostly a
> false-positive management problem — common names like Li or Wong — and
> the analyst's job is dispositioning alerts with a documented rationale,
> not just matching names. I built it with AI assistance; I designed the
> scoring rules and test cases and validated the results."

中文理解版：我用公开的 OFAC 制裁名单（约 19,600 条）做了一个姓名筛查
小工具。先把姓名标准化，再模糊匹配（拼写错误、姓名顺序不同也能命中），
然后用出生日期和国籍加减分——生日对上加分，生日不同扣分，因为那是
"不是同一个人"的证据。分数决定放行、人工复核还是上报，每次筛查都留
审计记录。最大的收获：筛查本质是误报管理问题（Li、Wong 这种常见名），
分析师的工作是给出有记录的处置理由，不只是对名字。AI 辅助开发，
规则和测试案例是我设计并验证的。

## 2. 三分钟版本：讲四个测试案例（打开网页演示）

1. **True match（91.2 分，Escalate）**：Polina Prigozhina，生日国籍全对上。
   名单里是 "PRIGOZHINA, Polina Evgenyevna"（姓在前、多了父名），
   标准化 + token 包含让它命中。≥90 分：暂停开户/付款，上报 Compliance。
2. **Same name, different person（Clear）**：Li Youmin，名单上是 1973 年生
   中国籍，客户是 1995 年生新加坡籍。名字完全一样，但生日不同 −15、
   国籍不同 −5 → 低于阈值放行。**这就是误报处理的核心。**
3. **Typo（80.1 分，Review）**：Igor Roten**burge**（拼错一个字母），
   生日国籍对上 → 进人工复核。模糊匹配的意义：坏人不会用正确拼写。
4. **Clear**：Johnny Wong 无命中——但筛查记录照样进审计日志，
   因为"查过且没问题"也要能证明给监管看。

## 3. 评分逻辑（被问细节时）

- 姓名最多 75 分：Jaro-Winkler（容忍拼写错误）+ 分词模糊匹配 +
  token 包含（客户记录常缺中间名）。单个常见词（如 "Li"）封顶 60 分，
  不能单独触发警报。
- 生日完全一致 +15，只对上年份 +5；国籍一致 +10。
- 生日不同 −15，国籍不同 −5（反证）。
- ≥90 上报 / 80–89 复核 / 70–79 低优先级复核 / <70 放行。
- 阈值是权衡：调低抓得更全但误报爆炸（分析师成本 + 客户体验），
  调高省人力但漏报是监管风险。生产环境阈值要回测 + 治理审批，
  不能拍脑袋——我这个是推理设定的，这点我会主动说。

## 4. 常见问题 Q&A

**Q: Why did you build this? / 为什么做这个？**
A: 转行 AML/KYC 前想真正理解筛查警报怎么产生、误报怎么处置，
而不只是看文章。也顺便把 NTU FlexiMasters 学的东西用上。
（英文照一分钟版本前两句。）

**Q: Did AI write the code? / 代码是 AI 写的吗？**
A: Yes, I used AI assistance for the code. I defined the requirements —
the scoring rules, the four test cases, the false-positive handling —
and I validated every result against the list data. I can walk through
any rule and explain why it's there.（诚实 + 把话题拉回业务理解。）

**Q: What's a false positive and why does it matter?**
A: 名单命中但不是同一个人，多为常见名/音译差异/资料不全。
银行绝大多数警报是误报，每条都要分析师处置，成本高、拖慢正常客户；
但处置不能凭感觉，要有记录的理由（生日/国籍不符），监管会抽查。

**Q: What lists do banks screen against?**
A: OFAC（美国）、UN、EU、新加坡 MAS 名单 + 内部名单，外加 PEP
（政治公众人物）和负面新闻。开户时查，名单更新时对存量客户重查，
付款也要查。我这个只用了 OFAC 公开名单做演示。

**Q: What would you do with a potential true match?**
A: 停：不办业务、不付款；收集更多识别信息（证件号、地址）核对；
上报 Compliance/MLRO；按规定可能要冻结并向监管报告。
一线分析师不自己决定放行真命中。**（记住：escalate, don't decide。）**

**Q: How is this different from production screening?**
A: 生产用供应商引擎（多名单、PEP、负面新闻）、maker-checker 双人复核、
案件管理、阈值回测和模型治理、记录保留。我的是缩小版，
但逻辑链（标准化→模糊匹配→识别信息佐证→分级处置→审计）是一样的。

**Q: Your background is healthcare — why compliance?**
A: 在 NUH 做病人登记和账单，核心就是高压下准确核对身份和资料、
零错误处理、留记录——和 KYC 运营是同一套能力，只是对象从病人变成客户。
三年绩效 Exceed Requirement。FlexiMasters FinTech 是补行业知识。
（用你简历里已确认的说法，不要编 AML 经验。）

**Q: What would you improve next?**
A: 常见名频率表（Li/Wong 自动降权）、语音匹配（Soundex，处理音译）、
用历史标注警报回测阈值、加 PEP 名单、批量筛查加速（索引分块）。

## 5. 红线（不要说的话）

- ❌ 不要说你有 AML/KYC 工作经验 —— 这是学习项目，你是转行者。
- ❌ 不要说代码全是自己手写的 —— 说 AI 辅助、你设计规则并验证。
- ❌ 不要承诺阈值/分数是行业标准 —— 是你的推理设定，生产要回测。
- ✅ 主动说局限性（第 4 问 production 那题）—— 面试官最吃这一套。

## 6. 30 分钟自学顺序

1. 打开网页，四个预设按钮各点一遍，看分数和理由（5 分钟）
2. 读 README 的 Method + False positives 两节（10 分钟）
3. 读本稿一分钟版 + Q&A，朗读英文版两遍（10 分钟）
4. 自己改一个输入试：比如把 true match 的生日改错一年，看分数怎么掉（5 分钟）
