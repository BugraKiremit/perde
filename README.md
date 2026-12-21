# Perde

[![CI](https://github.com/BugraKiremit/perde/actions/workflows/ci.yml/badge.svg)](https://github.com/BugraKiremit/perde/actions/workflows/ci.yml) · [Canlı uygulama](https://perde-3vmj.onrender.com) · [Kanban panosu](https://github.com/users/BugraKiremit/projects/1)

Kısa film festivalleri için başvuru, jüri değerlendirme ve gösterim programı sistemi.

YZM6443 Modern Yazılım Mühendisliği: Bulut ve DevOps dönem projesi · Buğra Kiremit (2304040295)

## Çözdüğü sorun

Küçük festivallerde başvurular form ve e-postayla toplanır, jüri puanları tablolarda birleştirilir. Kurala uymayan film geç fark edilir, jüri üyesi kendi okulunun filmini puanlayabilir, sert puan veren bir üye sıralamayı bozar. Perde bu adımları kurala bağlar ve her kararı kayda geçirir.

## Temel fonksiyonlar

| No | Fonksiyon | Ne yapar |
|---|---|---|
| F1 | Başvuru ve uygunluk | Filmi E1–E8 kurallarından geçirir, tüm hataları birlikte gösterir |
| F2 | Jüri ataması | Çıkar çatışmasını engeller, iş yükünü dengeler, uzmanlığı gözetir |
| F3 | Puanlama | Beş ağırlıklı ölçütle 0–100 puan üretir |
| F4 | Sıralama, seçki, program | Puanları z-skoruyla dengeler, seçkiyi salon ve saatlere yerleştirir |
| F5 | Raporlama | Panel, filtre, CSV dışa aktarım, işlem geçmişi |

## Fonksiyonel gereksinimler

- **FR-01** Başvuran, film bilgilerini girip kayıt oluşturmadan ön kontrol yapabilir.
- **FR-02** Sistem her başvuruyu sekiz kuralla kontrol eder ve sonucu saklar.
- **FR-03** Bir kişinin en fazla iki geçerli başvurusu olabilir; başvuran kendi filmini geri çekebilir.
- **FR-04** Yönetici bekleyen filmleri jüriye atar. Üye, kendi kurumunun ya da kendi filmini alamaz.
- **FR-05** Jüri üyesi yalnızca kendisine atanan filmi, seçki kapanana kadar puanlayabilir.
- **FR-06** Eksik puan varken seçki kapatılamaz.
- **FR-07** Program, 90 dakikalık seanslarla kurulur; aynı yönetmenin filmleri aynı saate konmaz.
- **FR-08** Yönetici sonuçları CSV olarak indirebilir.
- **FR-09** Başvuru, atama, puan, seçki ve program işlemleri denetim kaydına yazılır.
- **FR-10** Ziyaretçi, programı takvim dosyası (`/program.ics`) olarak indirip kendi takvimine ekleyebilir.

## Çalıştırma

Python 3.12 veya üstü gerekir.

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
uvicorn app.main:create_app --factory --reload
```

Adres: http://127.0.0.1:8000 · API dokümanı: http://127.0.0.1:8000/docs

Docker ile (uygulama 8000, Prometheus 9090):

```bash
docker compose up --build
```

İlk açılışta kurmaca demo verisi yüklenir. Hesaplar: `yonetim@perde.test`, `juri1@perde.test` … `juri5@perde.test`, `yonetmen1@perde.test` … `yonetmen10@perde.test`. Yerelde parola `perde-demo`, canlı ortamda `DEMO_PASSWORD` değişkeninden gelir.

## Test ve kalite

```bash
ruff format --check . && ruff check .
pytest --cov
pip-audit -r requirements.txt
```

CI, kapsam %85'in altına düşerse başarısız olur.

## CI/CD

Her push ve pull request'te: biçim ve statik analiz → testler → bağımlılık taraması → Docker imajı → konteyner duman testi. `main` dalında imaj GHCR'ye gönderilir. Render, kontroller geçince `render.yaml` ile yayına alır.

## İzleme

| Uç | Amaç |
|---|---|
| `/healthz` | Süreç ayakta mı |
| `/readyz` | Veritabanı erişilebilir mi |
| `/metrics` | Prometheus metrikleri |

Loglar stdout'a JSON yazılır, her yanıtta `X-Request-ID` bulunur. Uyarı kuralları `monitoring/alerts.yml` içindedir.

## Bilinen sınırlar

- Varsayılan veritabanı SQLite'tır ve tek kopya çalışır. Render'ın ücretsiz planında disk kalıcı değildir, yeniden başlayınca demo verisi baştan yüklenir.
- Giriş denemesi sınırı süreç belleğinde tutulur.
- Film dosyası yüklenmez, izleme bağlantısı saklanır.

## Belgeler

[Mimari ve veri modeli](docs/architecture.md) · [Kanban kartları](kanban/tasks.csv)
