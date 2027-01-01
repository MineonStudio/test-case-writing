from __future__ import annotations

MAIN_COLUMNS = [
    "用例编号", "所属模块", "用例标题", "优先级", "前置条件", "测试步骤",
    "执行方式", "期待结果", "测试结果", "归属专项", "执行备注",
]
CLARIFY_COLUMNS = [
    "待澄清编号", "所属模块", "问题描述", "缺失或冲突类型", "影响范围",
    "关联需求编号", "关联用例编号", "当前处理方式", "建议确认方", "状态",
]
DEV_COLUMNS = [
    "自查编号", "所属模块", "自查项", "不能黑盒执行的原因", "建议验证方式",
    "关联需求编号", "关联用例编号", "风险等级", "所需权限或环境", "备注",
]
MATRIX_COLUMNS = [
    "需求编号", "需求来源", "所属模块", "独立需求点", "测试对象", "风险等级",
    "适用测试专项", "关联用例编号", "覆盖状态", "未覆盖原因", "待澄清项编号",
]
CHANGE_COLUMNS = [
    "原用例编号", "新用例编号", "变更类型", "变更原因", "生效版本", "失效版本", "当前是否参与执行",
]
PLATFORM_COLUMNS = [
    "用例编号", "平台", "系统版本", "设备型号", "应用版本", "执行结果", "实测信息", "缺陷编号", "证据位置",
]
DEFAULT_SHEETS = ["测试用例", "统计", "待澄清清单", "研发单测与代码自查项"]
PRIORITIES = {"P0", "P1", "P2", "P3"}
READINESS = {"AI_READY", "AI_CONDITIONAL", "AI_ASSISTED", "MANUAL_ONLY", "DEV_CHECK", "NEEDS_CLARIFICATION"}
LEGACY_EXEC_MODES = {"AI 执行", "人工执行"}
RESULTS = {"未执行", "通过", "失败", "阻塞"}
FAILURE_CATEGORIES = {
    "PRODUCT_DEFECT", "AUTOMATION_ERROR", "LOCATOR_ERROR", "ENVIRONMENT_ERROR",
    "TEST_DATA_ERROR", "PRECONDITION_FAILED", "REQUIREMENT_UNCLEAR", "CASE_OUTDATED",
    "NETWORK_ERROR", "THIRD_PARTY_ERROR", "NEEDS_REVIEW",
}
COVER_STATES = {"已覆盖", "部分覆盖", "未覆盖", "待澄清", "不适用"}
CHANGE_TYPES = {"新增", "修改", "复用", "替代", "废弃", "暂停", "恢复", "缺陷回归", "拆分", "合并"}
DESIGN_STATUSES = {"可执行", "部分可执行", "待澄清", "观察项", "环境依赖", "研发自查", "不适用"}
SUPPORTED_DESIGN_SCHEMA = {"4.0.0"}
LEGACY_SCHEMA = {"3.0.0", "3.1.0"}
SCHEMA_VERSION = "4.0.0"
RUN_SCHEMA_VERSION = "1.0.0"
INACTIVE_LIFECYCLE = {"替代", "废弃", "暂停", "失效"}
VAGUE_EXPECTED = ["正常显示", "运行正常", "符合预期", "无异常", "成功即可", "页面正确", "显示正常", "功能正常", "操作成功", "没有异常", "逻辑正确", "数据正常", "体验良好", "响应较快"]
SECRET_MARKERS = ["password=", "passwd=", "token=", "cookie=", "authorization:", "bearer "]
