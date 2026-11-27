"""Lancement du serveur : python -m app  (variables HOST et PORT)."""

import os

import uvicorn


def main() -> None:
    uvicorn.run(
        "app.main:app",
        host=os.environ.get("HOST", "127.0.0.1"),
        port=int(os.environ.get("PORT", "8000")),
        server_header=False,  # [V09 corrigé] ne pas annoncer « uvicorn »
        proxy_headers=True,
    )


if __name__ == "__main__":
    main()
