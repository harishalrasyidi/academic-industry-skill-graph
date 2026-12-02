import sys
sys.path.insert(0, ".")
from app.services.catalog_loader import load_catalog
from app.services.entity_extractor import EntityExtractor
from app.services.intent_classifier import RuleBasedClassifier

cat = load_catalog()
ext = EntityExtractor()
clf = RuleBasedClassifier(cat)

samples = [
    "apa nama prodi beserta visi misi",
    "daftar kurikulum yang dimiliki program studi",
    "PEO program studi apa saja?",
    "capaian pembelajaran lulusan prodi",
    "referensi kurikulum dan badan akreditasi",
    "mapping KKNI di PEO",
    "domain PLO kognitif afektif",
    "mapping PEO ke PLO",
    "PLO dan matkul mappingnya gimana?",
    "CPMK dalam kurikulum",
    "komponen CLO condition action content criteria",
    "domain CPMK",
    "kategori pengetahuan CLO",
    "alignment PLO CLO",
    "tampilkan PLO 1.1 dan PEO B",
    "aktivitas pembelajaran media assessment PLO",
]
for q in samples:
    e = ext.extract(q)
    r = clf.classify(q, e)
    ents = [(x.entity_type, x.canonical) for x in e]
    if r.cq_id:
        print(f"{r.cq_id}  conf={r.confidence:.2f}  ent={ents}  | {q}")
    else:
        print(f"LOW  conf={r.confidence:.2f}  sugg={r.suggestions}  ent={ents}  | {q}")