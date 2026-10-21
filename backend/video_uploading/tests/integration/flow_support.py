"""What a client of the service does in the tests of the whole flow."""

import httpx

MiB = 1024 * 1024
SIZE = 10 * MiB + 1234  # 5 MiB + 5 MiB + 1234 bytes with the parts of 5 MiB


async def start(client: httpx.AsyncClient) -> dict:
    response = await client.post(
        "/uploads", json={"title": "Cats", "description": "", "content_type": "video/mp4", "size": SIZE}
    )
    assert response.status_code == 201
    return response.json()


async def send_parts(client: httpx.AsyncClient, video_id: str, numbers: list[int]) -> None:
    """What the browser does: asks for the URLs, then a PUT of the bytes of each part to its URL, nothing else."""
    signed = (await client.post(f"/uploads/{video_id}/parts", json={"numbers": numbers})).json()["parts"]
    async with httpx.AsyncClient() as storage:
        for part in signed:
            assert (await storage.put(part["url"], content=b"x" * part["length"])).status_code == 200
