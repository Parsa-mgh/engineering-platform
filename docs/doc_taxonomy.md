# Document taxonomy and discipline sections

The taxonomy exposes nine ordered sections: Telecom (TEL), Electrical (ELE), Instrumentation (INS), Fire & Gas (FG), P&ID-UFD Inputs (PID), HVAC, Civil (CIV), Procurement-MTO (PROC), and General (GEN). Telecom is a first-class section of its own, not a subset of Electrical.

Discipline assignment uses ordered, case-insensitive title-keyword patterns; the first matching pattern wins and GEN is the fallback. This classification is **inferred**, not official project discipline data: the source titles do not carry document codes, and keyword matches should be reviewed before they are treated as authoritative.

Preparability is inferred from ordered title patterns. A match assigns a deliverable class; no match leaves the title manual. Precedence layers are L1 Input / Manual (default), L2 Functional (Cause & Effect), L3 Detailed Design (design schedules and lists), and L5 Procurement (MTO and Cable Drum Allocation).

Unit and scope suffixes are removed when deriving generic title families, while the original title and extracted unit remain available in each classification row.

Known limitation: GEN rows need manual review. Other sections can also contain false positives or false negatives because classification is based on title text rather than approved document metadata.
