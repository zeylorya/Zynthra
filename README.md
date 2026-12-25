# Zynthra

## Download (one file, works offline)
Open [`zynthra.html`](zynthra.html) and press **Download raw file**. All wallpapers are inside it (about 85 MB).

On the website, **Settings > Data > Download Zynthra** builds the same file.

## Website
`index.html` plus the `walls/` folder. To host it with GitHub Pages: repo **Settings > Pages > Deploy from a branch > main, / (root)**.

## Changing it
Edit `src/zynthra.html`, then:

    npm install
    node src/build.mjs src/zynthra.html src/zynthra.min.html
    python3 src/walls.py

That rewrites `index.html` and `zynthra.html`.

## YouTube Music
Search results, albums, artists, playlists and lyrics come from the server (`server/ytm.py`, using the unofficial `ytmusicapi` library, no Google sign-in). Songs play in YouTube's own embedded player, which stays visible while it plays. It does not work from the downloaded file; Zynthra tries Audius and NetEase instead. No audio is downloaded or relayed.

## Chat server (Zynthra Haven and the AI relay)
The server is in `server/` and needs Python. Run `pip install -r requirements.txt` for YouTube Music. On Render: **New > Blueprint**, pick this repo, and it reads `render.yaml`. `KEY_CRAX` and `KEY_HMS` are only for AI; chat works with them empty.

Set `CHAT_DEFAULT` and `RELAY_DEFAULT` in `src/zynthra.html` to the service address, then open Chat and pick a name. An open Zynthra pings the server every 5 minutes so it stays awake.

- Anyone who has the server address can join Haven and read it.
- Direct messages pass through the server and are not end-to-end encrypted.
- Nothing is stored on the server for good. Friends and direct messages are saved in each browser. Haven history is cleared when the server restarts.
- A free server sleeps when unused, so the first connection takes about a minute.
- A direct message to someone offline is sent when you are both online.
