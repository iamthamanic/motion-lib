#!/usr/bin/env python3
from __future__ import annotations
import json, subprocess, sys
from datetime import datetime, timezone
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from motionlib.catalog import CatalogFilter, load_index, search_index
from motionlib.catalog_quality import audit_library, quality_status_counts, usage_tier_counts
from motionlib.quality_status import SERIES_CANDIDATE

def main():
    library = Path(sys.argv[1] if len(sys.argv)>1 else 'library')
    audit = audit_library(library, write=False, rebuild_index=False)
    idx = load_index(library/'index.json')
    series = search_index(idx, '', filters=CatalogFilter(quality_status=[SERIES_CANDIDATE], series_candidate_only=True, production_only=False))
    proof = {
        'schema':'motionlib.wp11_three_tiers_proof/1',
        'generated_at': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
        'git': {'head': subprocess.check_output(['git','rev-parse','HEAD'], cwd=ROOT, text=True).strip(),
                'branch': subprocess.check_output(['git','branch','--show-current'], cwd=ROOT, text=True).strip()},
        'audit_counts_by_status': audit.get('counts_by_status'),
        'usage_tiers': usage_tier_counts(idx),
        'series_search': {'unfiltered_count': len(series), 'sample_ids': [h['id'] for h in series[:8]]},
        'production_search_count': len(search_index(idx, '', production_only=True)),
    }
    out = library/'reports'/'wp11-three-tiers-proof.json'
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(proof, indent=2)+'\n', encoding='utf8')
    print(json.dumps(proof, indent=2))
    assert proof['series_search']['unfiltered_count']>0

if __name__=='__main__':
    main()
