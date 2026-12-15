# Carousel Splitter

Taglia un'immagine lunga in slide uguali (default 1080×1350), pronte per i caroselli di Instagram, LinkedIn e simili.

![Licenza: GPL-3.0-or-later](https://img.shields.io/badge/licenza-GPL--3.0--or--later-blue)

## Perché esiste

Questo programma l'ho creato con l'aiuto di [Claude](https://claude.ai), per evitare i siti web che offrono questo tipo di servizio. Quei siti richiedono di caricare le proprie immagini su server altrui e spesso guadagnano proprio sui dati: i file che carichi e le informazioni di navigazione.

Qui tutto avviene **in locale**, sul tuo computer: nessun upload, nessun account, nessun tracciamento, nessuna connessione di rete.

## Versione web

Non vuoi installare niente? Usa il programma direttamente dal browser, da computer o da telefono:

**https://filo-piants.github.io/carousel-splitter/**

Funziona anche qui tutto in locale: le immagini non vengono caricate da nessuna parte (la pagina blocca per intero le connessioni di rete). Puoi trascinare più immagini sulla pagina, incollarle con Ctrl+V oppure sceglierle dal dispositivo, poi scaricare le slide in un file ZIP. Da telefono c'è anche il pulsante per condividerle o salvarle direttamente nelle Foto.

## Download

Vai nella sezione [**Releases**](https://github.com/Filo-Piants/carousel-splitter/releases) e scarica il file per il tuo sistema.

### Linux (Flatpak)

```sh
flatpak install --user carousel-splitter.flatpak
flatpak run io.github.Filo_Piants.CarouselSplitter
```

Il runtime GNOME viene scaricato automaticamente da Flathub alla prima installazione. Se non hai Flathub configurato:

```sh
flatpak remote-add --if-not-exists --user flathub https://dl.flathub.org/repo/flathub.flatpakrepo
```

### Windows

Scarica `CarouselSplitter.exe` dalle Releases e fai doppio clic: non serve installare nulla. Puoi trascinare le immagini sulla finestra o caricarne più di una insieme. Il tema scuro si attiva da solo se Windows usa la modalità scura per le app, e segue il sistema anche se lo cambi mentre il programma è aperto.

Windows SmartScreen potrebbe mostrare un avviso ("Windows ha protetto il PC") perché l'eseguibile non è firmato: clicca su *Ulteriori informazioni* → *Esegui comunque*. Il codice è tutto in questa repo e l'eseguibile viene compilato automaticamente da GitHub Actions.

Per eseguirlo da sorgente: `pip install -r windows/requirements.txt` e poi `python windows/carousel_splitter_win.py`.

## Esecuzione da sorgente (Linux)

Servono Python 3, PyGObject, GTK 4.10+, libadwaita 1.4+ e gdk-pixbuf.

```sh
python3 linux/carousel_splitter.py
```

## Compilare il Flatpak in locale

```sh
flatpak install flathub org.gnome.Platform//50 org.gnome.Sdk//50
cd linux
flatpak-builder --user --install --force-clean build-dir io.github.Filo_Piants.CarouselSplitter.yml
```

## Note

Nel Flatpak l'app ha accesso alla home (`--filesystem=home`), così può salvare le slide accanto all'immagine originale. Se preferisci restringere i permessi, puoi sovrascriverli con Flatseal o con `flatpak override`.

## Licenza

[GPL-3.0-or-later](LICENSE)
