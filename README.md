# Academic Industry Skill Graph

Aplikasi Linked Open Data sederhana dengan Apache Jena Fuseki, FastAPI, SPARQL,
dan React/Vite. README ini berisi panduan instalasi dan menjalankan aplikasi secara
lokal di Windows.

Panduan deployment ke VPS/server dipisahkan di
[docs/production-deployment-flow.md](docs/production-deployment-flow.md).

## Struktur Dokumentasi

- [README ini](README.md): instalasi dan penggunaan lokal.
- [docs/demo-queries.md](docs/demo-queries.md): contoh query SPARQL OBC-ONTO.
- [docs/production-deployment-flow.md](docs/production-deployment-flow.md): deployment ke VPS.
- [ontology/OBC-ONTO/README.md](ontology/OBC-ONTO/README.md): ringkasan ontology OBC-ONTO.

## Prasyarat

Install tool berikut pada Windows:

- Java 21 LTS, untuk menjalankan Fuseki;
- Python 3.10 atau lebih baru, untuk FastAPI;
- Node.js LTS dan npm, untuk frontend React/Vite;
- Git;
- PowerShell.

Verifikasi:

```powershell
java -version
python --version
node --version
npm --version
git --version
```

## 1. Install Apache Jena Fuseki

Download Apache Jena Fuseki 6.2.0 dari Apache Archive:

<https://archive.apache.org/dist/jena/binaries/apache-jena-fuseki-6.2.0.tar.gz>

Ekstrak sehingga folder berikut tersedia:

```text
C:\jena-fuseki\apache-jena-fuseki-6.2.0
```

Pastikan file berikut ada:

```text
C:\jena-fuseki\apache-jena-fuseki-6.2.0\fuseki-server.bat
```

Verifikasi Java sebelum menjalankan Fuseki:

```powershell
java -version
```

### Menjalankan Fuseki

Buka PowerShell pertama:

```powershell
cd "C:\jena-fuseki\apache-jena-fuseki-6.2.0"
New-Item -ItemType Directory -Force -Path "C:\jena-fuseki\lod-data"
.\fuseki-server.bat --loc="C:\jena-fuseki\lod-data" --update /myDataset
```

Fuseki berjalan pada:

```text
http://localhost:3030
```

Dataset yang digunakan adalah `myDataset`. Endpoint query dan upload:

```text
http://localhost:3030/myDataset/query
http://localhost:3030/myDataset/data
```

Biarkan terminal Fuseki tetap terbuka selama aplikasi digunakan.

### Mengisi dataset contoh

Buka PowerShell kedua dari root project. Jalankan perintah berikut untuk meng-upload
dataset contoh:

```powershell
curl.exe --fail --request POST "http://localhost:3030/myDataset/data" `
  --header "Content-Type: text/turtle" `
  --data-binary "@backend/data/sample.ttl"
```

Untuk menggunakan dataset OBC-ONTO, gunakan file utama berikut:

```powershell
curl.exe --fail --request POST "http://localhost:3030/myDataset/data" `
  --header "Content-Type: text/turtle" `
  --data-binary "@ontology/OBC-ONTO/OBC-ONTO-Instance.ttl"
```

File `OBC-ONTO-Instance copy.ttl` adalah varian demo yang memiliki contoh tambahan
`owl:sameAs` ke Wikidata. Gunakan file tersebut hanya jika ingin mencoba navigasi
ke Wikidata.

> Upload dapat dijalankan ulang, tetapi triple dapat menjadi duplikat atau tergabung.
> Untuk dataset bersih, hentikan Fuseki, hapus isi `C:\jena-fuseki\lod-data`, buat
> ulang foldernya, lalu jalankan Fuseki dan upload kembali.

## 2. Setup FastAPI dengan virtual environment

Buka PowerShell kedua dari root project, atau gunakan terminal baru:

```powershell
cd backend
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

Jika PowerShell menolak aktivasi script, jalankan perintah berikut hanya untuk sesi
PowerShell saat ini, lalu ulangi aktivasi:

```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\.venv\Scripts\Activate.ps1
```

Atur environment variable agar backend mengakses Fuseki lokal:

```powershell
$env:FUSEKI_QUERY_URL = "http://localhost:3030/myDataset/query"
$env:FUSEKI_TIMEOUT_SECONDS = "30"
$env:CORS_ALLOW_ORIGINS = "http://localhost:5173,http://127.0.0.1:5173"
```

Jalankan FastAPI:

```powershell
python -m uvicorn app.main:app --reload --port 8000
```

Backend tersedia pada:

```text
http://localhost:8000
http://localhost:8000/docs
```

Biarkan terminal FastAPI tetap terbuka. Prefix `.venv` pada prompt PowerShell
menandakan virtual environment sedang aktif.

## 3. Setup dan menjalankan frontend

Buka PowerShell ketiga dari root project:

```powershell
cd frontend
npm ci
npm run dev
```

Jika `package-lock.json` belum tersedia atau dependency perlu diperbarui, gunakan
`npm install` sekali. Untuk penggunaan berikutnya, `npm ci` menjaga dependency sesuai
lockfile.

Vite menampilkan URL frontend, biasanya:

```text
http://localhost:5173
```

Buka halaman query:

```text
http://localhost:5173/query
```

Frontend menggunakan proxy Vite untuk meneruskan `/api` ke FastAPI. Karena itu,
frontend lokal tidak memerlukan URL backend production.

## 4. Urutan Menjalankan Aplikasi

Gunakan tiga terminal:

```text
Terminal 1: Fuseki
Terminal 2: FastAPI dengan .venv aktif
Terminal 3: Vite frontend
```

Urutannya:

1. Jalankan Fuseki.
2. Upload `backend/data/sample.ttl` atau dataset OBC-ONTO.
3. Aktifkan `.venv`, install dependency, dan jalankan FastAPI.
4. Install dependency frontend dan jalankan Vite.
5. Buka `http://localhost:5173/query`.
6. Jalankan query dari [docs/demo-queries.md](docs/demo-queries.md).

## 5. Verifikasi

Health check FastAPI:

```powershell
Invoke-RestMethod http://localhost:8000/api/health
```

Query langsung melalui backend:

```powershell
$body = @{ query = 'SELECT (COUNT(*) AS ?triples) WHERE { ?s ?p ?o }' } | ConvertTo-Json
Invoke-RestMethod http://localhost:8000/api/query `
  -Method Post `
  -ContentType 'application/json' `
  -Body $body
```

Query langsung ke Fuseki:

```powershell
curl.exe --get "http://localhost:3030/myDataset/query" `
  --header "Accept: application/sparql-results+json" `
  --data-urlencode "query=SELECT (COUNT(*) AS ?triples) WHERE { ?s ?p ?o }"
```

Jumlah triple harus lebih dari `0` setelah dataset di-upload.

## Endpoint Aplikasi

| Method | Endpoint | Kegunaan |
|---|---|---|
| `GET` | `/api/health` | Memeriksa backend |
| `POST` | `/api/query` | Menjalankan query SPARQL |
| `POST` | `/api/ask` | NL → CQ: klasifikasi intent lalu jalankan SPARQL/Cypher |
| `GET` | `/api/cq` | Daftar 15 Competency Question |
| `GET` | `/api/cq/{id}` | Detail CQ (SPARQL verbatim, Cypher, kolom) |
| `GET` | `/api/resources?uri=...` | Detail entity/resource RDF |
| `GET` | `/api/properties?uri=...` | Detail property RDF |
| `GET` | `/api/term-info?uri=...` | Mengklasifikasikan URI RDF |

Route frontend:

```text
/                    Halaman awal
/ask                 Natural Language: tanya → dapat query SPARQL/Cypher
/query               SPARQL Query Service
/cq                  CQ Catalog: 15 CQ + query SPARQL/Cypher (read-only)
/entity/:id          Detail entity/resource
/property/:id        Detail property
```

## Menghentikan Aplikasi

Hentikan proses pada setiap terminal dengan `Ctrl+C`.

Virtual environment dapat dinonaktifkan dengan:

```powershell
deactivate
```

Folder `.venv` dan `node_modules` tidak perlu di-commit ke Git.

## CQ Catalog & Test (SPARQL/Cypher)

Fitur NL → SPARQL/Cypher memakai catalog statis `backend/app/catalog/cq_catalog.yaml`.
SPARQL 15 CQ disimpan verbatim dan dilindungi SHA-256 (byte-identical); Cypher
direproduksi dari data Neo4j (n10s SHORTEN + ARRAY, prefix `OBC__`). CQ_04 memakai
varian kedua (aktif); CQ_15 nonaktif (class/property belum ada di ontology).

---

### Menjalankan Neo4j (opsional untuk eksekusi query penuh)

Jika ingin menjalankan query Cypher (bukan hanya menampilkan query string), Neo4j harus
diisi data terlebih dahulu. Lakukan langkah berikut di **PowerShell pertama** (atau sesi terpisah):

1. **Pastikan Neo4j terinstall dan plugin sudah ada** (`plugins/neosemantics-*.jar`, `plugins/apoc.jar`).
2. **Mulai Neo4j**: `.\neo4j.bat` (atau jalankan melalui docker).
3. **Masuk ke Neo4j Browser**: `http://localhost:7474/`.
4. **Jalankan perintah berikut urutan** (di Neo4j Browser):

   ```cypher
   // 1. Aktifkan konfigurasi n10s (SHORTEN = prefix OBC__, ARRAY = property jadi list)
   CALL n10s.graphconfig.init({
     handleVocabUris: "SHORTEN",
     handleMultival: "ARRAY"
   });

   // 2. Buat constraint unik (wajib, agar URI tidak duplikat)
   CREATE CONSTRAINT n10s_unique_uri FOR (r:Resource) REQUIRE r.uri IS UNIQUE;

   // 3. Import data OBC-ONTO (sesuai path file-mu)
   CALL n10s.rdf.import.fetch(
     "file:////C:/jena-fuseki/lod-data/ontology/OBC-ONTO/OBC-ONTO-Instance.ttl",
     "Turtle"
   );
   ```

5. **Verifikasi data**: `MATCH (n) RETURN labels(n), count(*)` → seharusnya muncul banyak node `OBC__*`.
   ```

Catatan: Langkah di atas hanya diperlukan jika ingin **menjalankan query Cypher** dan melihat hasil baris. Fitur **NL → query** (mengetik kalimat → mendapatkan query SPARQL/Cypher) tetap berjalan tanpa Neo4j sama sekali, bahkan tanpa password. Eksekusi database bersifat best-effort.

Jalankan test (dari folder `backend`):

```powershell
# Test catalog + SHA-256 (tidak butuh Fuseki/Neo4j)
python -m pytest tests/test_catalog_sha256.py -v

# Test ekivalensi SPARQL vs Cypher (butuh Fuseki + Neo4j hidup)
$env:FUSEKI_QUERY_URL = "http://localhost:3030/myDataset/query"
$env:NEO4J_PASSWORD = "password_neo4j"
python -m pytest tests/test_equivalence.py -v
```

Test ekivalensi otomatis di-skip jika Fuseki/Neo4j tidak dikonfigurasi. Inspeksi
schema Neo4j: `python scripts/neo4j_inspect.py` (set `NEO4J_PASSWORD` dulu).

Alur NL → query (endpoint `POST /api/ask`, tab "Natural language" di `/query`,
default): `EntityExtractor` (regex label + gazetteer) → `RuleBasedClassifier`
(paraphrase similarity + facet + concept gate) → kembalikan query SPARQL **dan**
Cypher beserta deskripsi CQ.

Fitur ini untuk pengguna umum: orang tidak perlu membuka dokumen CQ atau paham
Cypher/SPARQL — cukup tanya bahasa alami, lalu salin query yang siap pakai.
Eksekusi database bersifat **best-effort** dan tidak wajib: bila Fuseki/Neo4j
tidak dikonfigurasi atau tidak jalan, endpoint tetap `200` dan mengembalikan
query (`executed: false`); hasil baris hanya muncul bila DB tersedia. Parameter
pengguna **tidak pernah** disisipkan ke teks query; hanya kolom yang ditandai
`filterable` yang boleh difilter di level hasil. Bila keyakinan rendah atau
intent menargetkan CQ_15 (nonaktif), endpoint mengembalikan `top3` saran
alih-alih menebak.

Evaluasi intent (held-out, di luar paraphrase catalog):

```powershell
python scripts/intent_eval_report.py   # laporan top-1/top-3 + confusion matrix
```

Gate CI ada di `tests/test_intent_eval.py`.

## Deployment ke Server

Jangan menjalankan langkah deployment production dari README ini. Gunakan modul
terpisah:

[Alur Deployment Production](docs/production-deployment-flow.md)
