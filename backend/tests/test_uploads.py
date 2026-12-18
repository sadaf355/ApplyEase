from conftest import GOOD_ANSWERS

PDF = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"


def upload(client, auth, name="My CV.pdf", data=PDF, kind="application/pdf"):
    return client.post("/files/resume", headers=auth, files={"file": (name, data, kind)})


def test_upload_download_and_delete_round_trip(client, auth):
    r = upload(client, auth)
    assert r.status_code == 200, r.text
    info = r.json()
    assert info["name"] == "My CV.pdf" and info["size"] == len(PDF)
    got = client.get(f"/files/{info['id']}/download", headers=auth)
    assert got.status_code == 200 and got.content == PDF
    assert client.delete(f"/files/{info['id']}", headers=auth).status_code == 200
    assert client.get(f"/files/{info['id']}/download", headers=auth).status_code == 404


def test_rejects_wrong_type_wrong_signature_and_empty(client, auth):
    assert upload(client, auth, "virus.exe", b"MZ....").status_code == 400
    assert upload(client, auth, "fake.pdf", b"this is not a pdf").status_code == 400
    assert upload(client, auth, "empty.pdf", b"").status_code == 400


def test_rejects_oversized_files(client, auth):
    big = b"%PDF-" + b"0" * (5 * 1024 * 1024 + 10)
    assert upload(client, auth, "big.pdf", big).status_code == 413


def test_unsafe_names_are_sanitised(client, auth):
    r = upload(client, auth, "../../etc/passwd.pdf")
    assert r.status_code == 200 and r.json()["name"] == "passwd.pdf"


def test_files_are_private_to_their_owner(client, auth):
    file_id = upload(client, auth).json()["id"]
    other = client.post("/auth/register", json={"email": "file.other@example.com", "password": "another-long-password-1", "name": "O"})
    if other.status_code == 409:
        other = client.post("/auth/login", json={"email": "file.other@example.com", "password": "another-long-password-1"})
    headers = {"Authorization": f"Bearer {other.json()['access_token']}"}
    assert client.get(f"/files/{file_id}/download", headers=headers).status_code == 404
    assert client.delete(f"/files/{file_id}", headers=headers).status_code == 404


def test_cannot_confirm_without_an_uploaded_resume(client, auth):
    no_file = {k: v for k, v in GOOD_ANSWERS.items() if k != "resume__file"}
    client.patch("/applications/acme-data/draft", headers=auth, json={"step": 7, "answers": no_file})
    r = client.post("/applications/acme-data/confirm", headers=auth, json={"acknowledge": True})
    assert r.status_code == 400 and "resume" in r.json()["detail"].lower()


def test_cannot_use_someone_elses_file_id(client, auth):
    file_id = upload(client, auth).json()["id"]
    other = client.post("/auth/register", json={"email": "file.thief@example.com", "password": "another-long-password-1", "name": "T"})
    if other.status_code == 409:
        other = client.post("/auth/login", json={"email": "file.thief@example.com", "password": "another-long-password-1"})
    headers = {"Authorization": f"Bearer {other.json()['access_token']}"}
    answers = dict(GOOD_ANSWERS, resume__file=file_id)
    client.patch("/applications/acme-data/draft", headers=headers, json={"step": 7, "answers": answers})
    r = client.post("/applications/acme-data/confirm", headers=headers, json={"acknowledge": True})
    assert r.status_code == 400
