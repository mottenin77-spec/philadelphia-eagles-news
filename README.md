# Philadelphia Eagles News Collector

Philadelphia Eagles のニュースを毎日集めるための軽量ローカルアプリです。外部 Python パッケージなしで動きます。

## 使い方

収集だけ実行:

```bash
python3 -m eagles_news.collector
```

ローカルWebアプリを起動:

```bash
python3 app.py
```

起動後、ブラウザで `http://127.0.0.1:8765` を開きます。

同じWi-Fiのスマホから見る:

```bash
python3 app.py --host 0.0.0.0
```

表示された `Phone on same Wi-Fi: http://...:8765` のURLをスマホで開きます。Mac側でファイアウォール確認が出たら許可してください。

外出先から一時公開URLで見る:

```bash
scripts/start_public.sh
```

表示された `https://...trycloudflare.com` のURLをスマホで開きます。このURLはトンネルを動かしている間だけ有効です。

## 常設URLで公開する

GitHub Pagesで公開すると、Macを閉じていても固定URLで見られます。GitHub Actionsが毎日8:00 JSTごろにニュースを収集して、静的サイトを更新します。

公開用ファイルをローカルで作る:

```bash
python3 -m eagles_news.collector
python3 scripts/build_static.py
```

GitHubにこのフォルダをリポジトリとしてpushしたあと、Repository Settings → Pages → Source を `GitHub Actions` にします。URLは通常 `https://<githubユーザー名>.github.io/<リポジトリ名>/` になります。

## 出力

- `data/news.json`: 最新250件までの保存データ
- `data/daily/YYYY-MM-DD.md`: 日別の収集ログ

## 収集元

収集元は `config/sources.json` で管理しています。RSSまたはHTMLページを追加できます。
