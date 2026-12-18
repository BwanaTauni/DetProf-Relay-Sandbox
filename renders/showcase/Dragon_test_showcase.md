# Dragon_test.svg — stitch showcase

The attached SVG was sanitized and rendered at **1100 × 1100 px** for a **110 × 110 mm** design (10 px/mm). The ordered source has 34 drawable elements, 60 connected regions, four distinct flat-color palette entries, and no missing or stitchless regions in any showcase plan.

| Variant | Treatment | Stitches | DST |
|---|---|---:|---|
| auto | Automatic region classification | 40,633 | `Dragon_test_auto.dst` |
| relief | Automatic classification, macro-relief thread render | 40,633 | `Dragon_test_relief.dst` |
| motifs | Diamond motif, satin fallback for motif-empty micro-regions | 61,766 | `Dragon_test_motifs.dst` |
| combo | Diamond motif plus macro-relief | 61,766 | `Dragon_test_combo.dst` |

Each variant includes a PNG render and matching DST inside [Dragon_test_showcase.zip](Dragon_test_showcase.zip). The archive also contains the sanitized source and `MANIFEST.txt` with per-color stitch counts and file sizes.

Coverage check: all 34 source shape IDs are represented by regions; all 60 regions produce at least one stitch in every variant. Distinct exact SVG fill colors are kept in separate region components. This is a structural coverage check; fabric sampling remains necessary to validate real-world thread tension, density, and color appearance.
