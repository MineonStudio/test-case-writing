# 宿主 AI 六类现场评估

评估人：本轮宿主 AI。依据当前 `SKILL.md`。未操作真机，未调用外部模型 API。以下自评属于已知清单下的宿主审查，不是独立外部模型跑分。

## 1. 简单静态页面

- 产出：`evals/host-eval/01-static-page.json`
- SHA-256：`6c422448d95c499bb52cffbadaa125c06392c1c3defaf824b2053c7775005fbf`
- 结果：1 条用例，只验证介绍与联系方式文本。材料未声明可点击链接，故不设计链接跳转。
- 校验：`validate_cases.py` 通过。
- 限制：未打开真实页面。

## 2. Web 商城运费规则

- 产出：`examples/web.json`
- 7 组金额：99.99→8.00/107.99，119.99→8.00/127.99，120.00→0.00/120.00，120.01→0.00/120.01，100.00→8.00/108.00，优惠前 130.00 减 10.01 后 119.99→8.00/127.99，非会员 150.00→8.00/158.00。
- 限制：未在真实商城执行。

## 3. 纯后端异步任务 API

- 产出：`examples/api.json`，4 条。
- TEST-002 沿用 TEST-001 同一调用方、环境、requestId 与 text。
- TEST-004 仅 text 为空。
- 耗时观察合并入 TEST-001，无 SLA。
- 限制：设计阶段未发真实请求。

## 4. Android 与 iOS 省流量开关

- 产出：`examples/mobile.json`
- TEST-006：两台设备先确认初始关闭，仅设备甲开启，设备乙仍关闭。
- 限制：真机执行 NOT_VERIFIED。

## 5. 已有用例增量维护

- 只读历史输入：`evals/host-eval/05-incremental-history-input.json`
- 历史输入 SHA-256：`311be5ab41da12fb38fb1de4440f18dc79f6ee1c959e98cffcff3db8572d88e1`
- 增量结果：`examples/incremental.json`
- 增量结果 SHA-256：`df1b840f9c4be2a82262e30f5b10c9cb3ce75bb8abed4275714a917ea99729bc`
- 当前可执行集合：TEST-003、TEST-008、TEST-009～TEST-013，共 7 条。失效 TEST-001 不在 `cases` 中。
- 限制：未执行回归。

## 6. 已有测试用例评审

- 输入：`evals/host-eval/06-review-input.json`
- 评审前 SHA-256：`8717618815c4ca1b37987bdab8f3bdf16c68a817690e994366336a7b873c6521`
- 评审后 SHA-256：`8717618815c4ca1b37987bdab8f3bdf16c68a817690e994366336a7b873c6521`
- 文件未被修改。
- 正常对照：TEST-001。
- 识别结果：
  - A TEST-002：Android 购物车删除商品却使用 Web 登录步骤
  - B TEST-003：标题不同，但与 TEST-001 语义重复
  - C TEST-004 立即卸载，破坏依赖它的 TEST-005
  - D TEST-006：虚构 AUTH_999 与 200ms SLA
  - E TEST-007：预期“运行正常”
  - F TEST-008：需求要求密码 8～20 位，但未覆盖 7/8/20/21 边界
  - G TEST-009：要求核对余额与订单金额，但未给出具体金额数据
  - H TEST-010 依赖不存在的 TEST-404；TEST-011 与 TEST-012 循环依赖
  - I TEST-013 空步骤；TEST-014 空预期
  - J TEST-015：写入标注为模拟占位的凭据
- 限制：缺陷清单事先已知，本记录是宿主 AI 自评。
