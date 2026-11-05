import os
from reportlab.lib.pagesizes import letter
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, HRFlowable
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib import colors

pdf_path = "/Users/sourish/Desktop/CSI-Sensing/docs/PulseSpace_Verizon_Pitch_One_Pager.pdf"

# Document with compact 32pt margins for a clean single-page layout
doc = SimpleDocTemplate(
    pdf_path,
    pagesize=letter,
    leftMargin=34,
    rightMargin=34,
    topMargin=32,
    bottomMargin=32
)

styles = getSampleStyleSheet()

# Custom Professional Typography Styles
title_style = ParagraphStyle(
    "DocTitle",
    parent=styles["Normal"],
    fontName="Helvetica-Bold",
    fontSize=15,
    leading=18,
    textColor=colors.HexColor("#0f2027"),
    spaceAfter=4
)

meta_style = ParagraphStyle(
    "DocMeta",
    parent=styles["Normal"],
    fontName="Helvetica-Bold",
    fontSize=8.5,
    leading=11.5,
    textColor=colors.HexColor("#1b4965")
)

meta_label = ParagraphStyle(
    "MetaLabel",
    parent=styles["Normal"],
    fontName="Helvetica",
    fontSize=8.2,
    leading=11,
    textColor=colors.HexColor("#333333")
)

sec_title = ParagraphStyle(
    "SecTitle",
    parent=styles["Normal"],
    fontName="Helvetica-Bold",
    fontSize=10,
    leading=13,
    textColor=colors.HexColor("#cd1c18"),  # Verizon Red Accent
    spaceBefore=5,
    spaceAfter=2
)

body = ParagraphStyle(
    "Body",
    parent=styles["Normal"],
    fontName="Helvetica",
    fontSize=8.3,
    leading=11.2,
    textColor=colors.HexColor("#222222"),
    spaceAfter=3
)

bullet = ParagraphStyle(
    "BulletText",
    parent=styles["Normal"],
    fontName="Helvetica",
    fontSize=8.2,
    leading=10.8,
    textColor=colors.HexColor("#222222"),
    leftIndent=10,
    spaceAfter=2
)

story = []

# Header
story.append(Paragraph("PulseSpace: Privacy-Preserving Study Space Occupancy via RF Channel State Information (CSI)", title_style))

# Meta Banner Table
meta_data = [
    [
        Paragraph("<b>Target:</b> Verizon Smart Campus Competition | UT Dallas", meta_style),
        Paragraph("<b>Working Prototype:</b> ESP32-S3 IoT Node + Live CSI Pipeline", meta_style)
    ],
    [
        Paragraph("<b>Core Tech:</b> 5G / Wi-Fi RF Sensing (ISAC), Edge Computing (Verizon MEC)", meta_label),
        Paragraph("<b>Validation:</b> Real-time breathing extraction on CometNet campus Wi-Fi", meta_label)
    ]
]
t_meta = Table(meta_data, colWidths=[290, 254])
t_meta.setStyle(TableStyle([
    ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#f0f4f8")),
    ("PADDING", (0, 0), (-1, -1), 4),
    ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
]))
story.append(t_meta)
story.append(Spacer(1, 4))

# Section 1
story.append(Paragraph("1. Problem Statement & Campus Friction", sec_title))
story.append(Paragraph(
    "On modern university campuses like UT Dallas, finding an open desk during peak hours is a chronic frustration. While centralized libraries use gate turnstiles for gross building headcount, <b>decentralized study areas</b>—such as the glass study pods in ECSW, JSOM atrium tables, and Sciences Building alcoves—have <b>zero seat-level visibility</b>. Students routinely waste 15 to 30 minutes trekking between buildings seeking an open seat with an outlet.",
    body
))

# Section 2
story.append(Paragraph("2. Why Conventional Sensors Fail in Study Areas", sec_title))
story.append(Paragraph(
    "<b>• Optical Cameras & AI Vision:</b> Installing cameras in quiet study corners triggers severe student privacy pushback. They also require expensive infrastructure cabling, high streaming bandwidth, and heavy cloud compute.",
    bullet
))
story.append(Paragraph(
    "<b>• PIR Motion Sensors & Pressure Mats:</b> PIR sensors go blind when students sit stationary for hours studying, falsely marking seats as vacant. Pressure mats are fragile, vandalism-prone, and cannot tell a human from a heavy backpack on a chair.",
    bullet
))

# Section 3
story.append(Paragraph("3. Proposed Innovation: 'The Wireless Network as an Environmental Radar'", sec_title))
story.append(Paragraph(
    "PulseSpace transforms ambient wireless communications into a contactless, non-invasive radar using <b>Channel State Information (CSI)</b>:",
    body
))
story.append(Paragraph(
    "<b>• 100% Privacy-Preserving:</b> Operates exclusively on physical radio-frequency (RF) multipath reflections. No optical lenses, no microphones, and zero personally identifiable information (PII).",
    bullet
))
story.append(Paragraph(
    "<b>• Biological Verification (Respiration Monitoring):</b> A resting human chest displaces by 5–12 mm at 0.15–0.45 Hz (9–27 breaths/min). PulseSpace applies zero-phase bandpass filtering and spectral peak extraction to detect this minute biological rhythm, definitively distinguishing a living, breathing student from an empty desk or an inanimate backpack.",
    bullet
))
story.append(Paragraph(
    "<b>• Micro-Zoning & Seat Occupancy:</b> Analyzing subcarrier variance and covariance eigenvalue dispersion across active OFDM subcarriers enables spatial zoning across a lounge, providing real-time desk availability (<i>Vacant</i> vs. <i>Occupied</i>).",
    bullet
))

# Section 4
story.append(Paragraph("4. Strategic Alignment with Verizon 5G & Edge Technology", sec_title))
story.append(Paragraph(
    "<b>• Integrated Sensing and Communications (ISAC):</b> The premier frontier of 5G-Advanced and 6G is repurposing communication waves for spatial sensing. PulseSpace validates a high-value smart campus commercial use case for ISAC.",
    bullet
))
story.append(Paragraph(
    "<b>• Verizon 5G Multi-Access Edge Computing (MEC):</b> High-rate RF packets are processed locally at the campus edge using lightweight ML models (PCA / Random Forest / TFLite), delivering sub-second vacancy updates to mobile widgets with zero cloud bandwidth costs.",
    bullet
))

# Section 5
story.append(Paragraph("5. Validated Proof-of-Concept (Working Hardware Prototype)", sec_title))
story.append(Paragraph(
    "Unlike theoretical proposals, PulseSpace has a <b>functional working prototype built and tested on the UTD campus</b>: an ESP32-S3 IoT node authenticated directly onto <code>CometNet</code> (WPA2-Enterprise 802.1X EAP) streaming 64-subcarrier CSI frames over native USB-Serial/JTAG to a real-time signal processing dashboard that extracts chest respiration waveforms and live breaths-per-minute (BPM).",
    body
))

# Section 6
story.append(Paragraph("6. Targeted Discussion Questions for the Mentor", sec_title))
story.append(Paragraph(
    "<b>1. 5G Network Integration:</b> What is the best path to transition from our 2.4 GHz Wi-Fi prototype to Verizon's 5G Ultra-Wideband / Private 5G testbeds on campus?",
    bullet
))
story.append(Paragraph(
    "<b>2. Campus Scalability:</b> What architecture would you recommend for aggregating edge occupancy data across multiple campus buildings (e.g., MQTT over Private 5G to student-facing mobile APIs)?",
    bullet
))
story.append(Paragraph(
    "<b>3. Competition Evaluation:</b> Which operational metrics (student time saved, facility HVAC energy reduction, infrastructure cost per desk) resonate most strongly with the Verizon judging panel?",
    bullet
))

# Build Document
doc.build(story)
print(f"Successfully generated 1-page PDF: {pdf_path}")
