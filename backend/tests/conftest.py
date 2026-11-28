import os
import sys
import tempfile
from pathlib import Path


_测试目录 = tempfile.mkdtemp(prefix="shadowbay-test-")
os.environ["数据目录"] = _测试目录
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest  
from fastapi.testclient import TestClient  

from app import seed  
from app.db import 库路径  
from app.main import app  

设备 = {
    "设备键": "dev-pri-01",
    "别名": "插队试验台",
    "凭证指纹": "fp-pri",
}


@pytest.fixture()
def 客户端():
    if 库路径.exists():
        库路径.unlink()
    seed.初始化库()
    with TestClient(app) as c:
        yield c


@pytest.fixture()
def 离线设备(客户端):
    客户端.post("/设备册", json=设备)
    客户端.post("/设备册/断线", json={"设备键": 设备["设备键"]})
    return 设备["设备键"]


def 下发(客户端, 键, 优先级, 动作="动作"):
    r = 客户端.post(
        "/指令廊/下发",
        json={"设备键": 键, "动作": 动作, "载荷": {}, "优先级": 优先级},
    )
    assert r.status_code == 200, r.text
    return r.json()
