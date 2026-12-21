"""Compare pdfly signing and verification using disposable local test keys only."""

import asyncio
import runpy
import subprocess
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

import pdfly.cli
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives.serialization import pkcs12
from fastapi.testclient import TestClient
from fastmcp import Client
from fastmcp.client.transports import PythonStdioTransport
from pypdf import PdfReader, PdfWriter

import intpot


def fixture(directory: Path, pem: Path) -> Path:
    now = datetime.now(UTC)
    ca = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    signer = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    issuer = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, "Test CA")])
    subject = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, "Test signer")])

    def issue(name, key, is_ca):
        return (
            x509.CertificateBuilder()
            .subject_name(name)
            .issuer_name(issuer)
            .public_key(key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(now - timedelta(minutes=5))
            .not_valid_after(now + timedelta(days=1))
            .add_extension(x509.BasicConstraints(ca=is_ca, path_length=None), True)
            .add_extension(
                x509.SubjectKeyIdentifier.from_public_key(key.public_key()), False
            )
            .add_extension(
                x509.AuthorityKeyIdentifier.from_issuer_public_key(ca.public_key()),
                False,
            )
            .sign(ca, hashes.SHA256())
        )

    root = issue(issuer, ca, True)
    pem.write_bytes(root.public_bytes(serialization.Encoding.PEM))
    archive = directory / "test.p12"
    archive.write_bytes(
        pkcs12.serialize_key_and_certificates(
            b"test",
            signer,
            issue(subject, signer, False),
            [root],
            serialization.NoEncryption(),
        )
    )
    return archive


def native(*args):
    return subprocess.run(
        [Path(sys.executable).with_name("pdfly"), *args],
        capture_output=True,
        text=True,
        timeout=30,
    )


async def compare(root: Path) -> None:
    root.mkdir(parents=True, exist_ok=False)
    source = root / "unsigned.pdf"
    writer = PdfWriter()
    writer.add_blank_page(300, 400)
    writer.write(str(source))
    original = source.read_bytes()
    pem = root / "test-ca.pem"
    outputs = [root / f"{name}.pdf" for name in ("native", "http", "mcp")]
    with TemporaryDirectory() as private:
        archive = fixture(Path(private), pem)
        result = native("sign", source, "--p12", archive, "-o", outputs[0])
        assert result.returncode == 0, result.stderr
        control = native("check-sign", outputs[0], "--pem", pem, "--verbose")
        assert control.returncode == 0, control.stderr
        print(control.stdout.strip())
        app = intpot.load(pdfly.cli.__file__).select("sign")
        api = app.write(root / "sign_api.py", "api")
        server = app.write(root / "sign_mcp.py", "mcp")
        payload = {"filename": str(source), "p12": str(archive)}
        transport = PythonStdioTransport(server, python_cmd=sys.executable)
        web = runpy.run_path(str(api))["app"]
        with TestClient(web, raise_server_exceptions=False) as http:
            async with Client(transport) as client:
                request = {**payload, "output": str(outputs[1])}
                response = http.post("/sign", json=request)
                assert response.status_code == 200, response.text
                await client.call_tool("sign", {**payload, "output": str(outputs[2])})
                assert native("sign", source, "--p12", archive).returncode != 0
                assert http.post("/sign", json=payload).status_code == 500
                error = await client.call_tool("sign", payload, raise_on_error=False)
                assert error.is_error
    assert not archive.exists()
    assert source.read_bytes() == original
    app = intpot.load(pdfly.cli.__file__).select("check_sign").capture_stdout()
    api = app.write(root / "check_api.py", "api")
    server = app.write(root / "check_mcp.py", "mcp")
    transport = PythonStdioTransport(server, python_cmd=sys.executable)
    web = runpy.run_path(str(api))["app"]
    with TestClient(web, raise_server_exceptions=False) as http:
        async with Client(transport) as client:
            for path in [*outputs, source]:
                pages = PdfReader(path).pages
                assert len(pages) == 1 and tuple(pages[0].mediabox[2:]) == (300, 400)
                for verbose in (False, True):
                    args = ["--verbose"] if verbose else []
                    result = native("check-sign", path, "--pem", pem, *args)
                    data = {"filename": str(path), "pem": str(pem), "verbose": verbose}
                    response = http.post("/check-sign", json=data)
                    reply = await client.call_tool(
                        "check-sign", data, raise_on_error=False
                    )
                    if path == source:
                        assert result.returncode != 0 and response.status_code == 500
                        assert reply.is_error
                        continue
                    assert result.returncode == 0 and response.status_code == 200
                    assert not reply.is_error and len(reply.content) == 1
                    assert result.stdout.startswith("Check succeeded")
                    item = reply.content[0]
                    assert item.type == "text"
                    assert result.stdout == response.json()["result"] == item.text
                status = "rejected" if path == source else "verified"
                print(path.name, status, "by all three interfaces")


if __name__ == "__main__":
    asyncio.run(compare(Path(sys.argv[1]).resolve()))
