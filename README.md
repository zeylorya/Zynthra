# Zynthra

## Download (one file, works offline)
Open [`zynthra.html`](zynthra.html) and press **Download raw file**. The still wallpapers are inside it (about 10 MB). Animated wallpapers are on the website only.

On the website, **Settings > Data > Download Zynthra** builds the same file.

## Website
`index.html` plus the `walls/` folder. To host it with GitHub Pages: repo **Settings > Pages > Deploy from a branch > main, / (root)**.

## Changing it
Edit `src/zynthra.html`, then:

    npm install
    node src/build.mjs src/zynthra.html src/zynthra.min.html
    python3 src/walls.py

That rewrites `index.html` and `zynthra.html`.

You do not need to run these yourself: when a change to the source is merged into `main`, the **Build Zynthra site** workflow (`.github/workflows/build-zynthra.yml`) builds, checks, commits and redeploys it. To rebuild by hand, open **Actions > Build Zynthra site > Run workflow**.

## Chat server (Zynthra Haven and the AI relay)
The server is in `server/` and needs only Python. On Render: **New > Blueprint**, pick this repo, and it reads `render.yaml`. `KEY_CRAX` and `KEY_HMS` are only for AI; chat works with them empty.

Set `CHAT_DEFAULT` and `RELAY_DEFAULT` in `src/zynthra.html` to the service address, then open Chat and pick a name. An open Zynthra pings the server every 5 minutes so it stays awake.

- Anyone who has the server address can join Haven and read it.
- Direct messages pass through the server and are not end-to-end encrypted.
- Nothing is stored on the server for good. Friends and direct messages are saved in each browser. Haven history is cleared when the server restarts.
- A free server sleeps when unused, so the first connection takes about a minute.
- A direct message to someone offline is sent when you are both online.

## YouTube player
The YouTube page needs a [tglsc-yt-api](https://github.com/tglsc/tglsc-yt-api) server. Open YouTube, press **Server** and enter its address.

- On your computer: clone that repo, run `npm install`, `npm run setup:yt-dlp`, `npm start`, then use `http://localhost:5010`.
- On Render: **New > Blueprint** with Blueprint Path `render-video.yaml`. All video goes through this server, so it uses bandwidth quickly. YouTube also often blocks hosting providers.
- That server has no password here, so anyone who knows its address can use it.
- It takes video streams straight from YouTube, which YouTube's terms do not allow. It can stop working at any time.
