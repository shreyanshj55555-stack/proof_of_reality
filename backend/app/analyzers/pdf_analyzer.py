"""PDF forensic analyzer (Milestone 4: Reality Check — PDFs).

Uses PyMuPDF (import pymupdf) only — lightweight, local-first, zero paid APIs.
Never modifies original evidence files. Enforces page-processing, thumbnail,
DPI, and timeout limits from config.
"""

from __future__ import annotations

import re
import time
from pathlib import Path
from typing import Any
from uuid import uuid4

import pymupdf

from app.analyzers.base import (
    AnalysisOutput,
    ArtifactDraft,
    FindingDraft,
    MetadataDraft,
)

ANALYZER_NAME = "pdf_analyzer"
ANALYZER_VERSION = "0.1.0"

# Bounded object inspection per PDF to keep CPU/RAM predictable on 8 GB laptops
MAX_XREF_OBJECTS_TO_SCAN = 2000
MAX_FONT_NAMES_RECORDED = 100

_EOF_RE = re.compile(rb"%%EOF")
_ACTIVE_JS_RE = re.compile(rb"/(?:JS|JavaScript)\b")
_OPEN_ACTION_RE = re.compile(rb"/(?:OpenAction|AA)\b")
_LAUNCH_ACTION_RE = re.compile(rb"/Launch\b")
_RICH_MEDIA_RE = re.compile(rb"/RichMedia\b")
_SIG_TYPE_RE = re.compile(rb"/Type\s*/Sig\b|/FT\s*/Sig\b|/ByteRange\b")


def _parse_pdf_date(raw: str | None) -> str | None:
    """Parse PDF date string (e.g. 'D:20261224140500+05\'30\'') into comparable YYYYMMDDHHMMSS."""
    if not raw:
        return None
    cleaned = raw.strip()
    if cleaned.startswith("D:"):
        cleaned = cleaned[2:]
    digits = re.match(r"^(\d{8,14})", cleaned)
    if not digits:
        return None
    return digits.group(1).ljust(14, "0")


def _format_pdf_date_display(raw: str | None) -> str:
    if not raw or not raw.strip():
        return ""
    return raw.strip()[:64]


class PdfAnalyzer:
    name = ANALYZER_NAME
    version = ANALYZER_VERSION
    supported_evidence_type = "pdf"

    def analyze(
        self,
        file_path: Path,
        artifacts_dir: Path,
        *,
        max_pages_processed: int = 200,
        max_thumbnail_pages: int = 10,
        max_render_dpi: int = 144,
        timeout_seconds: int = 30,
    ) -> AnalysisOutput:
        tool_versions = {
            "pymupdf": getattr(pymupdf, "__version__", None),
        }
        output = AnalysisOutput(
            analyzer_name=self.name,
            analyzer_version=self.version,
            tool_versions=tool_versions,
        )

        started_monotonic = time.monotonic()
        doc = None
        try:
            pdf_bytes = file_path.read_bytes()
            file_size_bytes = len(pdf_bytes)
            doc = pymupdf.open(stream=pdf_bytes, filetype="pdf")

            if not doc.is_pdf:
                output.status = "failed"
                output.error_message = "File could not be opened as a valid PDF."
                output.findings.append(
                    FindingDraft(
                        rule_id="PDF_PARSE_ERROR",
                        test_name="PDF structure check",
                        status="error",
                        category="structure",
                        severity="info",
                        confidence="high",
                        title_public="Document could not be read",
                        title_technical="PyMuPDF did not recognize the file as a valid PDF",
                        observation_public="This file could not be opened as a readable PDF document.",
                        observation_technical="doc.is_pdf returned False.",
                        explanation="Truncated or malformed PDFs stop analysis safely without crashing.",
                        benign_explanation="Incomplete downloads or export errors can corrupt PDFs.",
                        limitations="No PDF forensic checks could be performed.",
                    )
                )
                return output

            # --- 0. Encrypted / Password-Protected Check ---
            if doc.needs_pass:
                output.status = "partial"
                output.metadata_entries.append(
                    MetadataDraft(
                        source_tool="pymupdf",
                        group_name="pdf_structure",
                        key_name="encrypted",
                        value_text="True (password required)",
                    )
                )
                output.findings.append(
                    FindingDraft(
                        rule_id="PDF_ENCRYPTED",
                        test_name="PDF encryption check",
                        status="inconclusive",
                        category="structure",
                        severity="info",
                        confidence="high",
                        title_public="Document is password-protected",
                        title_technical="PDF requires a user/owner password to decrypt contents",
                        observation_public=(
                            "This PDF is encrypted and requires a password, so its pages, "
                            "text, fonts, and embedded objects could not be inspected."
                        ),
                        observation_technical=(
                            f"doc.needs_pass=True (is_encrypted={doc.is_encrypted}, "
                            f"file_size={file_size_bytes} bytes)."
                        ),
                        explanation=(
                            "Password-protected PDFs cannot be read without the password. "
                            "This tool does not attempt to bypass or crack encryption."
                        ),
                        benign_explanation=(
                            "Banks, payroll systems, and legal portals routinely password-protect "
                            "PDF statements for privacy."
                        ),
                        limitations="Encrypted content cannot be assessed until decrypted externally.",
                    )
                )
                return output

            # --- 1. PDF Metadata ---
            raw_meta = doc.metadata or {}
            meta_fields = {
                "title": str(raw_meta.get("title") or "").strip(),
                "author": str(raw_meta.get("author") or "").strip(),
                "subject": str(raw_meta.get("subject") or "").strip(),
                "keywords": str(raw_meta.get("keywords") or "").strip(),
                "creator": str(raw_meta.get("creator") or "").strip(),
                "producer": str(raw_meta.get("producer") or "").strip(),
                "creationDate": _format_pdf_date_display(raw_meta.get("creationDate")),
                "modDate": _format_pdf_date_display(raw_meta.get("modDate")),
                "format": str(raw_meta.get("format") or "").strip(),
                "encryption": str(raw_meta.get("encryption") or "").strip(),
            }
            non_empty_meta = {k: v for k, v in meta_fields.items() if v}
            for k, v in sorted(non_empty_meta.items()):
                output.metadata_entries.append(
                    MetadataDraft(
                        source_tool="pymupdf",
                        group_name="pdf_metadata",
                        key_name=k,
                        value_text=v[:500],
                    )
                )

            if not non_empty_meta:
                output.findings.append(
                    FindingDraft(
                        rule_id="PDF_METADATA_MISSING",
                        test_name="PDF metadata inspection",
                        status="inconclusive",
                        category="metadata",
                        severity="info",
                        confidence="high",
                        title_public="No document metadata found",
                        title_technical="PDF Info dictionary contains no populated metadata fields",
                        observation_public=(
                            "This PDF has no author, creator, producer, or date details saved inside it."
                        ),
                        observation_technical="0 non-empty fields in PyMuPDF doc.metadata.",
                        explanation=(
                            "PDF metadata is optional. Missing metadata is informational only."
                        ),
                        benign_explanation=(
                            "Privacy tools, scanners, and web PDF exporters often omit or clear PDF metadata."
                        ),
                        limitations=(
                            "Missing metadata is NOT proof of tampering, and present metadata does not "
                            "provide a complete edit history."
                        ),
                    )
                )
            else:
                output.findings.append(
                    FindingDraft(
                        rule_id="PDF_METADATA_PRESENT",
                        test_name="PDF metadata inspection",
                        status="pass",
                        category="metadata",
                        severity="info",
                        confidence="high",
                        title_public=f"Document metadata found ({len(non_empty_meta)} fields)",
                        title_technical=f"Extracted {len(non_empty_meta)} PDF metadata field(s) via PyMuPDF",
                        observation_public=(
                            "Document details were found"
                            + (f" (created with {meta_fields['creator']})" if meta_fields["creator"] else "")
                            + (f" (producer: {meta_fields['producer']})" if meta_fields["producer"] else "")
                            + "."
                        ),
                        observation_technical=(
                            "Fields present: " + ", ".join(sorted(non_empty_meta.keys()))
                        ),
                        explanation=(
                            "PDF metadata records self-reported details such as the software used "
                            "to generate or export the PDF."
                        ),
                        benign_explanation=(
                            "Saving from Word, Chrome, Adobe, or a PDF editor legitimately sets "
                            "creator/producer fields and updates modification dates."
                        ),
                        limitations=(
                            "PDF metadata is easy to edit, does NOT provide a complete edit history, "
                            "and editing software tags never prove a document is fake."
                        ),
                        technical_details=non_empty_meta,
                    )
                )

                c_date = _parse_pdf_date(meta_fields["creationDate"])
                m_date = _parse_pdf_date(meta_fields["modDate"])
                if c_date and m_date and m_date < c_date:
                    output.findings.append(
                        FindingDraft(
                            rule_id="PDF_METADATA_DATES",
                            test_name="PDF date consistency check",
                            status="warning",
                            category="metadata",
                            severity="low",
                            confidence="medium",
                            title_public="Document dates appear out of order",
                            title_technical="PDF modDate precedes creationDate",
                            observation_public=(
                                f"The modification date ({meta_fields['modDate']}) is earlier than "
                                f"the creation date ({meta_fields['creationDate']})."
                            ),
                            observation_technical=(
                                f"modDate ({meta_fields['modDate']}) < creationDate ({meta_fields['creationDate']})."
                            ),
                            explanation=(
                                "Usually a document's modification date is the same as or later than "
                                "its creation date."
                            ),
                            benign_explanation=(
                                "Incorrect computer clocks, timezone differences, or PDF re-exporting "
                                "tools can create out-of-order dates innocently."
                            ),
                            limitations="Date mismatches alone cannot prove tampering or intent.",
                            technical_details={
                                "creationDate": meta_fields["creationDate"],
                                "modDate": meta_fields["modDate"],
                            },
                        )
                    )

            # --- 2. Document Structure & 3. Page Inspection ---
            total_pages = doc.page_count
            pages_to_inspect = min(total_pages, max_pages_processed)
            page_limit_reached = total_pages > max_pages_processed
            timed_out = False

            dimensions_set: set[str] = set()
            rotations_set: set[int] = set()
            fonts_set: set[str] = set()
            total_text_chars = 0
            total_image_objects = 0
            external_uris: set[str] = set()
            signature_widgets = 0

            thumb_count = 0
            artifacts_dir.mkdir(parents=True, exist_ok=True)
            artifacts_root = artifacts_dir.resolve()

            for page_idx in range(pages_to_inspect):
                if (time.monotonic() - started_monotonic) > timeout_seconds:
                    timed_out = True
                    output.status = "partial"
                    break

                page = doc.load_page(page_idx)
                rect = page.rect
                dim_label = f"{round(rect.width)}x{round(rect.height)} pt"
                dimensions_set.add(dim_label)
                rotations_set.add(int(page.rotation))

                # Text & image object counts
                page_text = page.get_text("text") or ""
                total_text_chars += len(page_text.strip())
                total_image_objects += len(page.get_images(full=True))

                # Fonts
                if len(fonts_set) < MAX_FONT_NAMES_RECORDED:
                    for font in page.get_fonts():
                        # font tuple: (xref, ext, type, basefont, name, encoding, ...)
                        font_name = str(font[3] or font[4] or "unknown").strip()
                        if font_name:
                            fonts_set.add(font_name)
                            if len(fonts_set) >= MAX_FONT_NAMES_RECORDED:
                                break

                # External links & signature widgets
                for link in page.get_links():
                    uri = link.get("uri")
                    if uri:
                        external_uris.add(str(uri)[:200])

                for widget in page.widgets() or []:
                    if widget.field_type == pymupdf.PDF_WIDGET_TYPE_SIGNATURE:
                        signature_widgets += 1

                # Render page preview PNG (capped to first max_thumbnail_pages)
                if page_idx < max_thumbnail_pages:
                    pix = page.get_pixmap(dpi=max_render_dpi, alpha=False)
                    thumb_filename = f"{uuid4()}.png"
                    out_path = (artifacts_root / thumb_filename).resolve()
                    out_path.relative_to(artifacts_root)
                    pix.save(str(out_path))
                    output.artifacts.append(
                        ArtifactDraft(
                            artifact_type="pdf_page_thumb",
                            page_number=page_idx + 1,
                            vault_filename=thumb_filename,
                            mime_type="image/png",
                            caption=(
                                f"Derived preview of page {page_idx + 1} of {total_pages} "
                                f"({max_render_dpi} DPI). Not original evidence."
                            ),
                        )
                    )
                    thumb_count += 1

            sorted_fonts = sorted(fonts_set)
            sorted_dims = sorted(dimensions_set)
            non_zero_rotations = sorted(r for r in rotations_set if r != 0)

            structure_meta = {
                "page_count": str(total_pages),
                "pages_inspected": str(pages_to_inspect),
                "page_dimensions": ", ".join(sorted_dims[:5]) or "unknown",
                "mixed_page_sizes": str(len(sorted_dims) > 1),
                "rotations": ", ".join(f"{r}°" for r in sorted(rotations_set)) or "0°",
                "font_count": str(len(sorted_fonts)),
                "fonts_sample": ", ".join(sorted_fonts[:15]) if sorted_fonts else "none",
                "total_text_chars": str(total_text_chars),
                "embedded_image_objects": str(total_image_objects),
                "thumbnails_rendered": str(thumb_count),
                "file_size_bytes": str(file_size_bytes),
            }
            for k, v in structure_meta.items():
                output.metadata_entries.append(
                    MetadataDraft(
                        source_tool="pymupdf",
                        group_name="pdf_structure",
                        key_name=k,
                        value_text=v[:500],
                    )
                )

            output.findings.append(
                FindingDraft(
                    rule_id="PDF_STRUCTURE",
                    test_name="PDF structure & page inspection",
                    status="inconclusive" if (page_limit_reached or timed_out) else "pass",
                    category="structure",
                    severity="info",
                    confidence="high",
                    title_public=f"Document has {total_pages} page(s)",
                    title_technical=(
                        f"Inspected {pages_to_inspect}/{total_pages} pages, "
                        f"{len(sorted_fonts)} font(s), {total_image_objects} image object(s)"
                    ),
                    observation_public=(
                        f"This PDF has {total_pages} page(s), {total_text_chars:,} text characters, "
                        f"and {total_image_objects} embedded image object(s)."
                        + (f" Previewed the first {thumb_count} page(s)." if thumb_count else "")
                    ),
                    observation_technical=(
                        f"Pages={total_pages} (inspected {pages_to_inspect}), "
                        f"Dimensions={', '.join(sorted_dims[:5])}, "
                        f"NonZeroRotations={non_zero_rotations or 'none'}, "
                        f"Fonts={len(sorted_fonts)}, TextChars={total_text_chars}, "
                        f"ImageObjects={total_image_objects}."
                    ),
                    explanation=(
                        "Document structure summarizes page sizes, fonts, text, and images. "
                        "Previews are rendered safely as images so active PDF scripts never execute."
                    ),
                    benign_explanation=(
                        "Scanned documents often contain 0 text characters and 1+ image per page. "
                        "Merged reports can naturally have mixed page sizes or rotated landscape pages."
                    ),
                    limitations=(
                        "Page structure and font lists alone cannot prove whether document content "
                        "is truthful or unauthorized."
                    ),
                    artifact_ref_index=0 if thumb_count > 0 else None,
                    technical_details={
                        **structure_meta,
                        "fonts": sorted_fonts,
                        "page_limit_reached": page_limit_reached,
                        "timed_out": timed_out,
                    },
                )
            )

            # --- 4. Modification Indicators: Incremental Updates (%%EOF) ---
            eof_count = len(_EOF_RE.findall(pdf_bytes))
            output.metadata_entries.append(
                MetadataDraft(
                    source_tool="pymupdf",
                    group_name="pdf_structure",
                    key_name="eof_markers_count",
                    value_text=str(eof_count),
                )
            )
            if eof_count > 1:
                output.findings.append(
                    FindingDraft(
                        rule_id="PDF_INCREMENTAL_UPDATES",
                        test_name="Incremental update (revision) check",
                        status="warning",
                        category="structure",
                        severity="low",
                        confidence="medium",
                        title_public=f"Document was saved or updated multiple times ({eof_count} revisions)",
                        title_technical=f"Detected {eof_count} %%EOF markers (incremental updates present)",
                        observation_public=(
                            f"Found {eof_count} revision markers inside this PDF, meaning new data was "
                            "appended after the file was first created."
                        ),
                        observation_technical=(
                            f"Raw byte scan found {eof_count} %%EOF markers (revisions > 1)."
                        ),
                        explanation=(
                            "PDFs allow appending changes to the end of a file instead of rewriting "
                            "everything. This shows the file went through multiple save steps."
                        ),
                        benign_explanation=(
                            "Filling out PDF forms, adding digital signatures, adding sticky notes/highlights, "
                            "or saving in Adobe/Preview legitimately creates incremental updates."
                        ),
                        limitations=(
                            "Incremental updates show a file was updated, NOT that it was forged or altered maliciously."
                        ),
                        technical_details={"eof_count": eof_count},
                    )
                )
            else:
                output.findings.append(
                    FindingDraft(
                        rule_id="PDF_INCREMENTAL_UPDATES",
                        test_name="Incremental update (revision) check",
                        status="pass",
                        category="structure",
                        severity="info",
                        confidence="high",
                        title_public="Single PDF save structure observed",
                        title_technical=f"Detected {eof_count} %%EOF marker (no incremental appends)",
                        observation_public="No multi-save incremental update markers were found.",
                        observation_technical=f"Raw byte scan found {eof_count} %%EOF marker.",
                        explanation="The PDF appears to have been written in a single pass.",
                        benign_explanation="Re-exporting or 'Print to PDF' flattens older revisions into one.",
                        limitations=(
                            "A single %%EOF marker does NOT prove the document was never edited before export."
                        ),
                        technical_details={"eof_count": eof_count},
                    )
                )

            # --- 5. Embedded Content & Active Actions ---
            emb_names = list(doc.embfile_names() or [])
            if emb_names:
                output.findings.append(
                    FindingDraft(
                        rule_id="PDF_EMBEDDED_FILES",
                        test_name="Embedded attachments check",
                        status="warning",
                        category="security_risk",
                        severity="medium",
                        confidence="high",
                        title_public=f"Document contains {len(emb_names)} embedded attachment(s)",
                        title_technical=f"PDF contains {len(emb_names)} embedded file(s)",
                        observation_public=(
                            f"Found {len(emb_names)} hidden or attached file(s) inside this PDF: "
                            f"{', '.join(emb_names[:5])}"
                        ),
                        observation_technical=f"embfile_names={emb_names[:20]}",
                        explanation=(
                            "PDFs can bundle other files inside themselves. Attachments are not extracted "
                            "or executed by this tool."
                        ),
                        benign_explanation=(
                            "Electronic invoices (e.g. ZUGFeRD/Factur-X), portfolios, and receipts "
                            "legitimately embed XML or supporting files."
                        ),
                        limitations="Presence of attachments is a review/safety note, not proof of wrongdoing.",
                        technical_details={"embedded_file_names": emb_names[:50]},
                    )
                )

            # Scan xref objects (bounded) for JavaScript, OpenAction, Launch, RichMedia, Signatures
            xref_limit = min(doc.xref_length(), MAX_XREF_OBJECTS_TO_SCAN)
            js_hits = 0
            open_action_hits = 0
            launch_hits = 0
            rich_media_hits = 0
            sig_xref_hits = 0

            for xref in range(1, xref_limit):
                try:
                    obj_str = doc.xref_object(xref, compressed=False)
                    if not obj_str:
                        continue
                    obj_bytes = obj_str.encode("latin-1", errors="ignore")
                except Exception:
                    continue

                if _ACTIVE_JS_RE.search(obj_bytes):
                    js_hits += 1
                if _OPEN_ACTION_RE.search(obj_bytes):
                    open_action_hits += 1
                if _LAUNCH_ACTION_RE.search(obj_bytes):
                    launch_hits += 1
                if _RICH_MEDIA_RE.search(obj_bytes):
                    rich_media_hits += 1
                if _SIG_TYPE_RE.search(obj_bytes):
                    sig_xref_hits += 1

            if js_hits or open_action_hits or launch_hits or rich_media_hits:
                signals: list[str] = []
                if js_hits:
                    signals.append(f"JavaScript ({js_hits})")
                if open_action_hits:
                    signals.append(f"automatic OpenAction/AA ({open_action_hits})")
                if launch_hits:
                    signals.append(f"Launch action ({launch_hits})")
                if rich_media_hits:
                    signals.append(f"RichMedia ({rich_media_hits})")

                output.findings.append(
                    FindingDraft(
                        rule_id="PDF_ACTIVE_CONTENT",
                        test_name="Active content & actions check",
                        status="warning",
                        category="security_risk",
                        severity="medium",
                        confidence="high",
                        title_public="Document contains interactive scripts or automatic actions",
                        title_technical=f"Detected active PDF actions: {', '.join(signals)}",
                        observation_public=(
                            "This PDF contains interactive scripts or automatic actions "
                            f"({', '.join(signals)}). This app did NOT run them."
                        ),
                        observation_technical=(
                            f"Scanned {xref_limit - 1} xref objects: js={js_hits}, "
                            f"open_action={open_action_hits}, launch={launch_hits}, rich_media={rich_media_hits}."
                        ),
                        explanation=(
                            "Scripts and automatic actions can run when a PDF opens in some viewers. "
                            "They are flagged for safety and closer inspection."
                        ),
                        benign_explanation=(
                            "Interactive tax forms, print buttons, and some official PDF forms "
                            "legitimately use JavaScript or OpenAction."
                        ),
                        limitations="Active content is a technical/safety signal, not proof of forgery.",
                        technical_details={
                            "js_hits": js_hits,
                            "open_action_hits": open_action_hits,
                            "launch_hits": launch_hits,
                            "rich_media_hits": rich_media_hits,
                        },
                    )
                )
            else:
                output.findings.append(
                    FindingDraft(
                        rule_id="PDF_ACTIVE_CONTENT_NONE",
                        test_name="Active content & actions check",
                        status="pass",
                        category="security_risk",
                        severity="info",
                        confidence="high",
                        title_public="No scripts or automatic actions detected",
                        title_technical=f"No JavaScript, OpenAction, Launch, or RichMedia found in {xref_limit - 1} xref objects",
                        observation_public=(
                            "No embedded JavaScript, launch commands, or automatic open actions were found."
                            + (f" ({len(external_uris)} external web link(s) present.)" if external_uris else "")
                        ),
                        observation_technical=(
                            f"Scanned {xref_limit - 1} xref objects; 0 active script/action hits. "
                            f"External URIs={len(external_uris)}."
                        ),
                        explanation="Active scripting features were not detected in the inspected objects.",
                        benign_explanation="Standard documents and exported PDFs rarely need scripts.",
                        limitations=(
                            "Only static object tags were scanned; this is not a full antivirus sandbox."
                        ),
                        technical_details={"external_uri_count": len(external_uris)},
                    )
                )

            # --- 6. Digital Signatures (Presence vs Cryptographic Validity Strictly Separate) ---
            sig_flags = int(doc.get_sigflags() or 0)
            has_signature_indicators = sig_flags > 0 or signature_widgets > 0 or sig_xref_hits > 0

            output.metadata_entries.append(
                MetadataDraft(
                    source_tool="pymupdf",
                    group_name="pdf_structure",
                    key_name="signature_detected",
                    value_text=str(has_signature_indicators),
                )
            )

            if has_signature_indicators:
                output.findings.append(
                    FindingDraft(
                        rule_id="PDF_DIGITAL_SIGNATURES",
                        test_name="Digital signature detection",
                        status="inconclusive",
                        category="integrity",
                        severity="info",
                        confidence="high",
                        title_public="Digital signature detected (not cryptographically verified)",
                        title_technical=(
                            f"PDF signature indicators found (sigflags={sig_flags}, "
                            f"widgets={signature_widgets}, sig_xrefs={sig_xref_hits}); "
                            "cryptographic verification not performed"
                        ),
                        observation_public=(
                            "This PDF contains a digital signature field, but this local tool does "
                            "not verify certificate trust chains or cryptographic validity."
                        ),
                        observation_technical=(
                            f"Signature presence detected (sigflags={sig_flags}, widgets={signature_widgets}, "
                            f"xref_hits={sig_xref_hits}). Presence and cryptographic validity are reported separately."
                        ),
                        explanation=(
                            "Detecting a signature field only tells us a signature structure exists in "
                            "the file — it does NOT tell us whether the signature is valid, expired, or trusted."
                        ),
                        benign_explanation=(
                            "Validly signed documents and unsigned/re-saved copies can both contain signature fields."
                        ),
                        limitations=(
                            "To verify cryptographic signature validity and signer certificates, open the "
                            "document in a dedicated PDF signature verifier (such as Adobe Reader or a PKI tool)."
                        ),
                        technical_details={
                            "signature_present": True,
                            "cryptographic_verified": False,
                            "sig_flags": sig_flags,
                            "signature_widgets": signature_widgets,
                            "sig_xref_hits": sig_xref_hits,
                        },
                    )
                )
            else:
                output.findings.append(
                    FindingDraft(
                        rule_id="PDF_DIGITAL_SIGNATURES",
                        test_name="Digital signature detection",
                        status="pass",
                        category="integrity",
                        severity="info",
                        confidence="high",
                        title_public="No PDF digital signature fields found",
                        title_technical="No PDF digital signature fields or /Sig objects detected",
                        observation_public="This PDF does not contain an embedded PDF digital signature.",
                        observation_technical="sigflags=0, signature_widgets=0, sig_xref_hits=0.",
                        explanation="Most everyday PDFs are unsigned unless explicitly signed by an organization.",
                        benign_explanation="Unsigned PDFs are completely normal for receipts, scans, and exports.",
                        limitations="Absence of a digital signature does not indicate manipulation.",
                        technical_details={
                            "signature_present": False,
                            "cryptographic_verified": False,
                        },
                    )
                )

            return output

        except Exception as exc:
            output.status = "failed"
            output.error_message = "The stored PDF could not be parsed cleanly."
            output.findings.append(
                FindingDraft(
                    rule_id="PDF_PARSE_ERROR",
                    test_name="PDF decode check",
                    status="error",
                    category="structure",
                    severity="info",
                    confidence="high",
                    title_public="Document could not be analyzed",
                    title_technical="Malformed or corrupted PDF encountered during analysis",
                    observation_public="The PDF data could not be parsed safely for analysis.",
                    observation_technical=f"{type(exc).__name__}: {exc}",
                    explanation="Corrupted or non-standard PDFs stop analysis safely without crashing.",
                    benign_explanation="Incomplete downloads or storage errors can damage PDF files.",
                    limitations="No forensic PDF checks could be completed.",
                )
            )
            return output
        finally:
            if doc is not None:
                doc.close()
