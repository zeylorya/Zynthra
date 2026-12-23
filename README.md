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
