# STAC GEE Explorer

Aplikacja Streamlit do wyszukiwania scen satelitarnych przez STAC API, uzupełniania wyników o dane pogodowe z Open-Meteo oraz wyświetlania wybranej sceny w Google Earth Engine.

Najważniejszym elementem konfiguracji jest poprawne zalogowanie do Google Earth Engine oraz ustawienie projektu Google Cloud. Bez tego tabela scen może działać, ale podgląd sceny w GEE może zwrócić błąd `ee.Initialize: no project found`.

## Co robi aplikacja

1. Użytkownik podaje współrzędne punktu, zakres dat i maksymalne zachmurzenie.
2. Program wyszukuje sceny satelitarne przez STAC API.
3. Wyniki są wyświetlane w tabeli z podstawowymi metadanymi.
4. Dla dat scen pobierane są dane pogodowe z Open-Meteo.
5. Sceny otrzymują prosty ranking użyteczności.
6. Użytkownik wybiera scenę z listy.
7. Aplikacja wyszukuje odpowiadającą scenę w Google Earth Engine.
8. Na mapie można wyświetlić RGB, NDVI i NDWI.
9. Dla wybranej sceny można wygenerować kod JavaScript do dalszej pracy w Google Earth Engine Code Editor.

## Struktura projektu

```text
stac_gee_explorer/
│
├── app.py
├── requirements.txt
├── README.md
│
└── src/
    ├── __init__.py
    ├── config.py
    ├── stac_client.py
    ├── weather_client.py
    ├── scoring.py
    └── gee_client.py
```

## Wymagania

Do uruchomienia projektu potrzebne są:

- Python 3.10 lub nowszy,
- dostęp do internetu,
- konto Google z dostępem do Google Earth Engine,
- projekt Google Cloud z włączonym Google Earth Engine API.

## Instalacja

Najpierw przejdź do folderu projektu:

```bash
cd stac_gee_explorer
```

Utwórz środowisko wirtualne:

```bash
python -m venv .venv
```

Aktywuj środowisko.

Windows PowerShell:

```bash
.venv\Scripts\activate
```

Linux/macOS:

```bash
source .venv/bin/activate
```

Zainstaluj biblioteki:

```bash
pip install -r requirements.txt
```

## Konfiguracja Google Earth Engine

Najpierw zaloguj się do Google Earth Engine:

```bash
earthengine authenticate --force
```

Po wykonaniu tej komendy otworzy się przeglądarka. Zaloguj się na konto Google, które ma dostęp do Earth Engine.

Następnie ustaw projekt Google Cloud używany przez Earth Engine:

```bash
earthengine set_project TWOJ_PROJECT_ID
```

Przykład:

```bash
earthengine set_project stac-gee-explorer-123456
```

`TWOJ_PROJECT_ID` to identyfikator projektu Google Cloud, a nie jego nazwa wyświetlana.

Projekt Google Cloud powinien mieć:

- włączone Google Earth Engine API,
- dostęp do Earth Engine,
- uprawnienia dla konta Google, którego używasz.

Jeżeli projekt nie zostanie ustawiony, przy próbie wyświetlania sceny w GEE może pojawić się błąd:

```text
EEException: ee.Initialize: no project found. Call with project=
```

W takim przypadku ponownie wykonaj:

```bash
earthengine set_project TWOJ_PROJECT_ID
```

## Uruchomienie aplikacji

Po instalacji bibliotek i konfiguracji Google Earth Engine uruchom aplikację:

```bash
streamlit run app.py
```

Po chwili aplikacja powinna otworzyć się w przeglądarce. Jeżeli nie otworzy się automatycznie, skopiuj z terminala adres podobny do:

```text
http://localhost:8501
```

## Szybkie uruchomienie po pierwszej konfiguracji

Jeżeli projekt był już wcześniej skonfigurowany, zwykle wystarczy:

Windows PowerShell:

```bash
cd stac_gee_explorer
.venv\Scripts\activate
streamlit run app.py
```

Linux/macOS:

```bash
cd stac_gee_explorer
source .venv/bin/activate
streamlit run app.py
```

## Obsługa aplikacji

W panelu bocznym należy podać:

- szerokość geograficzną,
- długość geograficzną,
- datę początkową,
- datę końcową,
- maksymalne zachmurzenie,
- maksymalną liczbę wyników,
- kolekcję STAC,
- informację, czy pobierać dane pogodowe z Open-Meteo.

Następnie kliknij przycisk:

```text
Szukaj scen
```

Po wyszukaniu wyników można wybrać scenę z listy, zobaczyć jej footprint, sprawdzić dane pogodowe oraz wyświetlić ją w Google Earth Engine.

## Kod do Google Earth Engine

Aplikacja może wygenerować kod JavaScript dla wybranej sceny. Kod można skopiować albo pobrać jako plik `.js`.

Wygenerowany kod zawiera:

- punkt użytkownika,
- bufor obszaru analizy,
- zakres dat,
- filtr kafla MGRS, jeżeli jest dostępny,
- wyszukiwanie sceny w kolekcji Sentinel-2 w GEE,
- warstwę RGB,
- NDVI,
- NDWI,
- przykładowy eksport do Google Drive.

## Ważna uwaga o STAC i GEE

STAC jest używany do wyszukiwania i oceny scen, a Google Earth Engine do ich wyświetlania i dalszej analizy.

Nie należy zakładać, że identyfikator `item_id` ze STAC zawsze będzie taki sam jak `system:index` w Google Earth Engine. Dlatego aplikacja szuka odpowiedniej sceny w GEE na podstawie daty, lokalizacji i kafla MGRS, a następnie sortuje wyniki po zachmurzeniu.

## Najczęstsze problemy

### `ee.Initialize: no project found`

Oznacza to, że Google Earth Engine nie ma ustawionego projektu Google Cloud.

Rozwiązanie:

```bash
earthengine set_project TWOJ_PROJECT_ID
```

Następnie uruchom ponownie aplikację:

```bash
streamlit run app.py
```

### Aplikacja nie znajduje scen

Możliwe przyczyny:

- zbyt krótki zakres dat,
- zbyt niski limit zachmurzenia,
- błędne współrzędne,
- brak danych dla wybranej kolekcji,
- chwilowy problem z API.

Spróbuj zwiększyć zakres dat lub podnieść maksymalne zachmurzenie.

### Tabela działa, ale podgląd GEE nie działa

Wyszukiwanie STAC i pobieranie pogody nie wymagają poprawnej konfiguracji GEE. Podgląd sceny w GEE już jej wymaga.

Sprawdź kolejno:

```bash
earthengine authenticate --force
earthengine set_project TWOJ_PROJECT_ID
streamlit run app.py
```

## Możliwe rozszerzenia

- wczytywanie AOI z pliku GeoJSON,
- obsługa Sentinel-1 i Landsat,
- eksport wyników do CSV lub GeoJSON,
- porównanie kilku scen w czasie,
- automatyczny eksport wybranej sceny z GEE do Google Drive,
- rozbudowany ranking scen,
- klasyfikacja scen jako dobra, średnia lub słaba.
