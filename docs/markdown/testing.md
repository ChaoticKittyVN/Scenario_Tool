# 测试指南

本文档介绍如何运行和编写测试。

## 测试概述

Scenario Tool 使用 pytest 作为测试框架。本机回归和协作者首次使用验收分开记录；本机通过不代表独立环境已验收。

测试数量会随功能变化；覆盖率必须通过当前代码重新生成，不在文档中保留容易过期的固定百分比。

---

## 安装测试依赖

```bash
python -m pip install -r requirements.txt -r requirements-dev.txt
```

这将安装：
- `pytest` - 测试框架
- `pytest-cov` - 测试覆盖率
- `pytest-mock` - Mock 工具
- `pytest-xdist` - 并行测试
- `pytest-timeout` - 测试超时
- `black` - 代码格式化（可选）
- `flake8` - 代码检查（可选）
- `mypy` - 类型检查（可选）

---

## 运行测试

### 运行所有测试

```bash
pytest tests/ -v
```

Windows 上设置 `CKS_TEST_EXCEL=1` 后运行测试可额外启用真实 Excel 集成用例。测试仅操作临时工作簿。

### 协作者首次试用

见随工具包分发的[首次试用指南](../../agent_tools/testing.md)。协作者使用示例数据核对安装和实际操作，无需安装开发测试依赖。

### 运行特定模块的测试

```bash
# 运行 core 模块测试
pytest tests/core/ -v

# 运行 engines 模块测试（待实现）
pytest tests/engines/ -v
```

### 运行特定测试文件

```bash
pytest tests/core/test_param_translator.py -v
```

### 运行特定测试函数

```bash
pytest tests/core/test_param_translator.py::TestParamTranslator::test_translate -v
```

---

## 测试覆盖率

### 生成覆盖率报告

```bash
# 终端输出
pytest --cov=. --cov-report=term-missing

# HTML 报告
pytest --cov=. --cov-report=html

# 两者都生成
pytest --cov=. --cov-report=term-missing --cov-report=html
```

### 查看 HTML 报告

```bash
# Windows
start htmlcov/index.html

# Linux/Mac
open htmlcov/index.html
```

### 发布前记录覆盖率

发布前安装 `requirements-dev.txt`，重新运行覆盖率命令，并以生成报告为准。不要沿用旧版本的测试数量或覆盖率数字。

---

## 测试目录结构

```
tests/
├── core/                         # 配置、引擎加载、生成与统计测试
├── engines/                      # 引擎测试扩展位置
├── gui/                          # GUI 控制器、样式和工具箱测试
├── test_param_updater.py         # 参数更新与参数表同步测试
├── test_variant_agent_export.py  # Agent 差分文档测试
├── test_table_transform.py       # 通用表格变更测试
└── test_workflow_runner.py       # 批量工作流测试
```

---

## 测试特性

### 1. 参数化测试

使用 `@pytest.mark.parametrize` 减少代码重复：

```python
@pytest.mark.parametrize("param_type,param_value,expected", [
    ("Music", "音乐1", "music1"),
    ("Music", "音乐2", "music2"),
    ("Speaker", "角色A", "character_a"),
])
def test_translate(self, translator, param_type, param_value, expected):
    """测试参数翻译"""
    assert translator.translate(param_type, param_value) == expected
```

### 2. Fixture 支持

提供可复用的测试组件：

```python
@pytest.fixture
def mock_translator(self):
    """创建模拟的翻译器"""
    translator = Mock(spec=ParamTranslator)
    translator.translate.side_effect = lambda type_, value: f"translated_{value}"
    return translator
```

### 3. Mock 对象隔离

使用 Mock 确保单元测试的独立性：

```python
from unittest.mock import Mock, patch

def test_with_mock(self):
    mock_obj = Mock()
    mock_obj.method.return_value = "mocked"
    assert mock_obj.method() == "mocked"
```

### 4. 临时文件系统

使用 `tmp_path` fixture 避免测试污染：

```python
def test_with_temp_file(self, tmp_path):
    test_file = tmp_path / "test.txt"
    test_file.write_text("content")
    assert test_file.read_text() == "content"
```

---

## 集成测试

运行集成测试：

```bash
py _test_all.py
```

集成测试内容：
- 模块导入
- 彩色日志系统
- 配置管理（引擎切换）
- 引擎注册表
- 参数翻译器
- 异常系统
- 常量管理
- 参数映射更新

---

## 编写测试

### 测试文件命名

- 测试文件以 `test_` 开头
- 测试类以 `Test` 开头
- 测试函数以 `test_` 开头

```python
# tests/core/test_example.py
class TestExample:
    def test_something(self):
        assert True
```

### 测试组织

按功能组织测试类：

```python
class TestBasicFunctionality:
    """测试基础功能"""

    def test_feature_a(self):
        pass

    def test_feature_b(self):
        pass

class TestAdvancedFunctionality:
    """测试高级功能"""

    def test_feature_c(self):
        pass
```

### 使用 Fixtures

```python
@pytest.fixture
def sample_data(self):
    """提供测试数据"""
    return {"key": "value"}

def test_with_fixture(self, sample_data):
    assert sample_data["key"] == "value"
```

### 参数化测试

```python
@pytest.mark.parametrize("input,expected", [
    (1, 2),
    (2, 4),
    (3, 6),
])
def test_double(self, input, expected):
    assert input * 2 == expected
```

---

## 测试最佳实践

### 1. 测试命名要清晰

```python
# ✅ 好的命名
def test_translate_returns_correct_value_for_valid_input(self):
    pass

# ❌ 不好的命名
def test_1(self):
    pass
```

### 2. 一个测试只测一件事

```python
# ✅ 好的做法
def test_translate_with_valid_input(self):
    result = translator.translate("Music", "音乐1")
    assert result == "music1"

def test_translate_with_invalid_input(self):
    result = translator.translate("Music", "不存在")
    assert result == "不存在"
```

### 3. 使用有意义的断言消息

```python
# ✅ 好的做法
assert result == expected, f"Expected {expected}, got {result}"
```

### 4. 测试边界条件

```python
def test_with_empty_string(self):
    assert translator.translate("Music", "") == ""

def test_with_none(self):
    assert translator.translate("Music", None) == None

def test_with_special_characters(self):
    assert translator.translate("Music", "音乐-1") == "music_1"
```

### 5. 保持测试独立

每个测试应该独立运行，不依赖其他测试的状态。

---

## 待完成测试

- [ ] `tests/test_resource_validator.py` - 资源验证测试
- [ ] `tests/test_resource_syncer.py` - 资源同步测试
- [ ] `tests/engines/renpy/` - Ren'Py 引擎生成器测试
- [ ] `tests/engines/naninovel/` - Naninovel 引擎生成器测试
- [ ] `tests/engines/utage/` - Utage 引擎输出与专用流程测试

---

## 故障排除

### 测试失败？

1. 查看详细错误信息：`pytest tests/ -v`
2. 运行单个失败的测试：`pytest tests/core/test_xxx.py::test_yyy -v`
3. 使用 `--pdb` 进入调试器：`pytest tests/ --pdb`

### 导入错误？

确保项目根目录在 Python 路径中：
```bash
# Windows
set PYTHONPATH=%PYTHONPATH%;%CD%

# Linux/Mac
export PYTHONPATH="${PYTHONPATH}:$(pwd)"
```

### 覆盖率不准确？

清除缓存后重新运行：
```bash
pytest --cache-clear --cov=. --cov-report=html
```

---

## 下一步

- [开发指南](development.md) - 贡献代码
- [架构设计](architecture.md) - 了解项目架构
- [常见问题](faq.md) - 测试相关问题

---

## 相关文件

- `tests/` - 测试目录
- `tests/conftest.py` - 全局 fixtures
- `_test_all.py` - 集成测试脚本
- `requirements-dev.txt` - 开发依赖
