# Zynthra

The whole site is one file: [`index.html`](index.html). Edit it directly; there is no build step.

To use it offline, open `index.html` on GitHub and press **Download raw file**. To host it: repo **Settings > Pages > Deploy from a branch > main, / (root)**.

No wallpapers are built in. Add your own under **Settings > Appearance > Wallpaper**.

## Chat server (Zynthra Haven and the AI relay)
The server is in `server/` and needs only Python. On Render: **New > Blueprint**, pick this repo, and it reads `render.yaml`. `KEY_CRAX` and `KEY_HMS` are only for AI; chat works with them empty.

Set `CHAT_DEFAULT` and `RELAY_DEFAULT` in `index.html` to the service address, then open Chat and pick a name. An open Zynthra pings the server every 5 minutes so it stays awake.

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
