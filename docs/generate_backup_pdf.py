import os
import re
from reportlab.lib.pagesizes import letter
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib import colors

pdf_path = "/Users/sourish/Desktop/CSI-Sensing/docs/Backup_Idea_Campus_Emergency_Fall_Detection.pdf"

# Document configured with compact margins for an exact single-page layout
doc = SimpleDocTemplate(
    pdf_path,
    pagesize=letter,
    leftMargin=34,
    rightMargin=34,
    topMargin=32,
    bottomMargin=32
)

styles = getSampleStyleSheet()

title_style = ParagraphStyle(
    "DocTitle",
    parent=styles["Normal"],
    fontName="Helvetica-Bold",
    fontSize=14.5,
    leading=17.5,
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
    fontSize=9.8,
    leading=12.5,
    textColor=colors.HexColor("#cd1c18"),  # Verizon Red
    spaceBefore=5,
    spaceAfter=2
)

body = ParagraphStyle(
    "Body",
    parent=styles["Normal"],
    fontName="Helvetica",
    fontSize=8.2,
    leading=11.1,
    textColor=colors.HexColor("#222222"),
    spaceAfter=3
)

bullet = ParagraphStyle(
    "BulletText",
    parent=styles["Normal"],
    fontName="Helvetica",
    fontSize=8.1,
    leading=10.7,
    textColor=colors.HexColor("#222222"),
    leftIndent=10,
    spaceAfter=2
)

story = []

# Title
story.append(Paragraph("GuardianVision: Automated Campus Fall & Medical Emergency Detection via Edge Vision & 5G", title_style))

# Meta Banner Table
meta_data = [
    [
        Paragraph("<b>Category:</b> Backup Idea | Verizon Smart Campus Competition", meta_style),
        Paragraph("<b>Target Response:</b> UT Dallas Police (UTDPD), Patrol & University EMS", meta_style)
    ],
    [
        Paragraph("<b>Core Tech:</b> Edge Computer Vision, Pose Estimation, 5G MEC, Fast Alerting", meta_label),
        Paragraph("<b>Focus Areas:</b> Heatstroke, Fainting, Seizures, Slip-and-Falls, Night Safety", meta_label)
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
story.append(Paragraph("1. The Problem Statement & Critical Emergency Window", sec_title))
story.append(Paragraph(
    "Across large university campuses like UT Dallas, sudden life-threatening medical events—such as <b>severe heatstroke during Texas summers, epileptic seizures, diabetic fainting, or traumatic slip-and-falls</b>—frequently happen in isolated outdoor walkways, parking structures (PS1, PS3, PS4), or late at night. When an incapacitated person cannot reach their phone or a blue emergency call box, they often remain unnoticed for 10 to 25 critical minutes, jeopardizing survival and clinical recovery.",
    body
))

# Section 2
story.append(Paragraph("2. The Proposed Solution: Autonomous Edge Video Intelligence", sec_title))
story.append(Paragraph(
    "<b>GuardianVision</b> interfaces with existing campus security cameras and new outdoor smart nodes to detect acute medical emergencies in real time without human dispatchers needing to monitor hundreds of screens simultaneously:",
    body
))
story.append(Paragraph(
    "<b>• Temporal Skeleton Pose Estimation:</b> Lightweight AI models (YOLOv8-Pose / RTMPose) track human skeletal keypoints (head, shoulders, hips, knees). The algorithm measures sudden downward vertical acceleration followed by a prolonged horizontal posture change.",
    bullet
))
story.append(Paragraph(
    "<b>• False Positive Suppression:</b> Distinguishes genuine medical collapses from benign activities (e.g., resting on the lawn, tying shoelaces, dropped items) by analyzing post-fall immobility duration, limb tremors (seizure signature), and lack of deliberate recovery movement.",
    bullet
))
story.append(Paragraph(
    "<b>• Instantaneous Triaged Dispatch:</b> Upon confirmation (within 2–3 seconds), GuardianVision triggers an automated high-priority alert to the UTDPD / Campus EMS dashboard with exact GPS coordinates, building/pole ID, and an auto-blurred event clip for rapid triage.",
    bullet
))

# Section 3
story.append(Paragraph("3. Strategic Alignment with Verizon 5G & Mobile Edge Computing (MEC)", sec_title))
story.append(Paragraph(
    "<b>• High-Uplink Wireless Connectivity:</b> Streaming high-resolution video across remote parking structures and outdoor pedestrian plazas is cost-prohibitive with fiber. Verizon's 5G Ultra-Wideband delivers multi-gigabit wireless uplink directly from smart light poles.",
    bullet
))
story.append(Paragraph(
    "<b>• Verizon 5G MEC (Sub-20ms Processing):</b> Deep learning vision models execute directly at the network edge on Verizon MEC servers, avoiding cloud egress lag, reducing bandwidth costs, and guaranteeing instantaneous response times.",
    bullet
))
story.append(Paragraph(
    "<b>• Privacy-by-Design Architecture:</b> Video feeds are analyzed ephemerally in RAM at the edge and immediately discarded. No facial recognition or biometric identities are cataloged; the system only extracts anonymous coordinate skeletons and emergency triggers.",
    bullet
))

# Section 4
story.append(Paragraph("4. Campus Impact & Scalable ROI", sec_title))
story.append(Paragraph(
    "<b>• Drastic Response Time Reduction:</b> Cuts medical intervention time from ~15 minutes down to under 90 seconds, directly saving lives during cardiac arrests and heatstroke crises.",
    bullet
))
story.append(Paragraph(
    "<b>• Zero Additional Security Personnel Needed:</b> Eliminates manual dispatch fatigue by automating 24/7 scanning of blind spots and low-traffic parking garages.",
    bullet
))

# Section 5
story.append(Paragraph("5. Discussion Questions for the Mentor", sec_title))
story.append(Paragraph(
    "<b>1. Dispatch Protocols:</b> What are the technical, legal, and operational hurdles when integrating automated computer vision alerts with university 911 / police dispatch CAD systems?",
    bullet
))
story.append(Paragraph(
    "<b>2. Bandwidth & Privacy Optimization:</b> How can Verizon's 5G MEC best handle localized camera video processing so that raw video never leaves the edge node, maintaining strict FERPA and student privacy compliance?",
    bullet
))
story.append(Paragraph(
    "<b>3. Pitch Comparison:</b> Between an infrastructure-free RF/CSI approach (PulseSpace) and a vision-based emergency response system (GuardianVision), which problem domain tends to score higher in the Smart Campus judging rubric?",
    bullet
))

doc.build(story)

# Verify single page
with open(pdf_path, "rb") as f:
    counts = re.findall(rb'/Count\s+(\d+)', f.read())
    print(f"Generated PDF: {pdf_path} (Page count: {counts})")

