# Mimari ve veri modeli

## Katmanlar

```mermaid
flowchart LR
  T[Tarayıcı] --> W[web: sayfalar ve API]
  W --> S[services: FestivalService]
  S --> D[domain: saf iş kuralları]
  S --> M[(SQLite / SQLAlchemy)]
  P[Prometheus] -->|/metrics| W
```

- **domain** iş kurallarını içerir; HTTP ve veritabanı bilmez, bu yüzden tek başına test edilir.
- **services** kuralları veriyle birleştirir ve işlem (transaction) sınırını belirler.
- **web** kimlik, rol, CSRF ve sunumla ilgilenir.

## Başvuru durumları

```mermaid
stateDiagram-v2
  [*] --> basvuruldu: kurallar geçti
  [*] --> uygun_degil: kural ihlali
  basvuruldu --> juride: jüri atandı
  juride --> seckide
  juride --> elendi
  basvuruldu --> geri_cekildi
  juride --> geri_cekildi
  seckide --> geri_cekildi
```

## Veri modeli

```mermaid
erDiagram
  USERS ||--o{ FILMS : basvurur
  FILMS ||--o{ ELIGIBILITY_CHECKS : kontrol
  FILMS ||--o{ ASSIGNMENTS : atanir
  USERS ||--o{ ASSIGNMENTS : puanlar
  ASSIGNMENTS ||--o| SCORES : puan
  FILMS ||--o| SCREENINGS : gosterim
  USERS { int id string email string role string institution string expertise }
  FILMS { int id string code string title string category int duration_min string status }
  ELIGIBILITY_CHECKS { string code bool passed string actual string expected }
  SCORES { int story int directing int cinematography int originality int sound float total }
  SCREENINGS { string hall datetime starts_at datetime ends_at }
  AUDIT_LOGS { datetime at string actor string action string target }
```

`(film_id, juror_id)` çifti tekildir: aynı üye aynı filme iki kez atanamaz.

## Uygunluk kuralları

| Kod | Kural |
|---|---|
| E1 | Süre: kurmaca ≤ 30, belgesel ≤ 45, animasyon ve deneysel ≤ 20 dakika |
| E2 | Yapım yılı festival yılından en fazla iki yıl eski |
| E3 | Türkçe ve sözsüz olmayan filmde altyazı |
| E4 | Gösterim hakkı onayı |
| E5 | https izleme bağlantısı |
| E6 | Sinopsis 50–1000 karakter |
| E7 | Kişi başına en fazla iki film |
| E8 | Son başvuru tarihi |

## Algoritmalar

**Jüri ataması.** Uygun üyesi en az olan film önce atanır. Üyeler en az yük, uzmanlık uyumu ve kimlik numarasına göre sıralanır. Sonuç belirlenimcidir (deterministik).

**Puan dengeleme.** Ağırlıklar: hikâye %30, yönetmenlik %25, görüntü %20, özgünlük %15, ses %10. Her üyenin puanı kendi ortalaması ve standart sapmasıyla z-skoruna, sonra tüm jürinin ölçeğine çevrilir. Üçten az puan veren üyede ham puan kullanılır. En yüksek ve en düşük ham puan farkı 25 ve üstüyse film "jüri ayrıştı" diye işaretlenir.

**Program.** Filmler First-Fit Decreasing ile 90 dakikalık seanslara doldurulur, araya 5 dakika konur. Yönetmen çakışması olan salon ve saat atlanır.

## Güvenlik

scrypt parola özeti, imzalı oturum çerezi (SameSite=Lax, üretimde Secure), CSRF anahtarı, rol kontrolü, dakikada beş hatalı giriş sınırı, CSP ve ilgili başlıklar, Jinja2 otomatik kaçış, CSV formül koruması. Konteyner root olmayan kullanıcıyla çalışır. Loglara e-posta yazılmaz.

## Karar kayıtları

| Karar | Neden | Bedeli |
|---|---|---|
| Tek servis (monolit) | Küçük kapsam, tek geliştirici | Parçalar ayrı ölçeklenemez |
| SQLite | Kurulumsuz, demo için yeterli | Tek kopya; PostgreSQL için `DATABASE_URL` ve sürücü eklenmeli |
| Sunucuda HTML | Derleme adımı yok | Sayfa yenilenerek çalışır |
| Render | Dockerfile'dan doğrudan yayın | Ücretsiz planda uyku ve geçici disk |
