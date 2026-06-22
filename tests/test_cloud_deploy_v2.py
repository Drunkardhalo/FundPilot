from pathlib import Path


def test_cloud_deploy_files_exist_and_bind_port():
    root = Path(__file__).resolve().parents[1]

    start_sh = (root / "start.sh").read_text(encoding="utf-8")
    procfile = (root / "Procfile").read_text(encoding="utf-8")
    render_yaml = (root / "render.yaml").read_text(encoding="utf-8")

    assert "--server.address=0.0.0.0" in start_sh
    assert "${PORT:-8501}" in start_sh
    assert "--server.port=$PORT" in procfile
    assert "mountPath" in render_yaml
    assert "data" in render_yaml
