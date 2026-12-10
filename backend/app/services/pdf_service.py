"""
PDF Generation Service

This module provides functionality to generate prescription PDFs using ReportLab.
"""

from reportlab.lib.pagesizes import letter
from reportlab.lib import colors
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from io import BytesIO
from datetime import datetime
from typing import List, Dict


class PDFService:
    """Service for generating prescription PDFs."""
    
    def __init__(self):
        self.styles = getSampleStyleSheet()
        self._setup_custom_styles()
    
    def _setup_custom_styles(self):
        """Setup custom paragraph styles."""
        self.styles.add(ParagraphStyle(
            name='CustomTitle',
            parent=self.styles['Heading1'],
            fontSize=18,
            textColor=colors.HexColor('#008080'),
            spaceAfter=30,
            alignment=1  # Center
        ))
        
        self.styles.add(ParagraphStyle(
            name='CustomHeading',
            parent=self.styles['Heading2'],
            fontSize=14,
            textColor=colors.HexColor('#333333'),
            spaceAfter=12
        ))
        
        self.styles.add(ParagraphStyle(
            name='CustomBody',
            parent=self.styles['Normal'],
            fontSize=11,
            textColor=colors.HexColor('#444444'),
            spaceAfter=10
        ))

        # Table cell styles - cells must be Paragraph flowables to wrap text
        self.styles.add(ParagraphStyle(
            name='TableCell',
            parent=self.styles['Normal'],
            fontName='Helvetica',
            fontSize=9,
            leading=11,
            textColor=colors.HexColor('#333333')
        ))
        self.styles.add(ParagraphStyle(
            name='TableLabel',
            parent=self.styles['Normal'],
            fontName='Helvetica-Bold',
            fontSize=9,
            leading=11,
            textColor=colors.HexColor('#333333')
        ))
        self.styles.add(ParagraphStyle(
            name='TableHeader',
            parent=self.styles['Normal'],
            fontName='Helvetica-Bold',
            fontSize=10,
            leading=12,
            textColor=colors.white
        ))
    
    def generate_prescription_pdf(
        self,
        patient_name: str,
        patient_email: str,
        doctor_name: str,
        doctor_qualifications: str,
        consultation_id: str,
        consultation_date: str,
        prescriptions: List[Dict]
    ) -> BytesIO:
        """
        Generate a prescription PDF.
        
        Args:
            patient_name: Patient's full name
            patient_email: Patient's email
            doctor_name: Doctor's name
            doctor_qualifications: Doctor's qualifications
            consultation_id: Consultation ID
            consultation_date: Consultation scheduled date
            prescriptions: List of prescription dictionaries with keys:
                - name: Medicine name
                - aushadha_kala: Medication timing (Abhakta, Pragbhakta, etc.)
                - anupana: Vehicle/adjuvant (warm water, honey, ghee, etc.)
                - notes: Additional notes
        
        Returns:
            BytesIO object containing the PDF data
        """
        buffer = BytesIO()
        doc = SimpleDocTemplate(
            buffer,
            pagesize=letter,
            rightMargin=72,
            leftMargin=72,
            topMargin=72,
            bottomMargin=72
        )
        
        elements = []

        def cell(text, style='TableCell'):
            return Paragraph(str(text) if text not in (None, '') else '', self.styles[style])

        # Title
        elements.append(Paragraph("Ayurveda Prescription", self.styles['CustomTitle']))
        elements.append(Spacer(1, 0.2 * inch))

        # Patient and Doctor Information
        info_data = [
            [cell('Patient Information', 'TableLabel'), ''],
            [cell('Name:'), cell(patient_name)],
            [cell('Email:'), cell(patient_email)],
            ['', ''],
            [cell('Doctor Information', 'TableLabel'), ''],
            [cell('Name:'), cell(doctor_name)],
            [cell('Qualifications:'), cell(doctor_qualifications)],
            ['', ''],
            [cell('Consultation Details', 'TableLabel'), ''],
            [cell('Consultation ID:'), cell(consultation_id)],
            [cell('Date:'), cell(consultation_date)]
        ]
        
        info_table = Table(info_data, colWidths=[2 * inch, 4 * inch])
        info_table.setStyle(TableStyle([
            ('FONTNAME', (0, 0), (-1, -1), 'Helvetica'),
            ('FONTSIZE', (0, 0), (-1, -1), 10),
            ('TEXTCOLOR', (0, 0), (-1, -1), colors.HexColor('#333333')),
            ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
            ('VALIGN', (0, 0), (-1, -1), 'TOP'),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#CCCCCC')),
            ('ROWBACKGROUNDS', (0, 0), (0, -1), [colors.HexColor('#F0F0F0')]),
            ('ROWBACKGROUNDS', (0, 4), (4, -1), [colors.HexColor('#F0F0F0')]),
            ('ROWBACKGROUNDS', (0, 8), (8, -1), [colors.HexColor('#F0F0F0')]),
        ]))
        
        elements.append(info_table)
        elements.append(Spacer(1, 0.3 * inch))
        
        # Prescriptions Table
        elements.append(Paragraph("Prescribed Medicines", self.styles['CustomHeading']))
        
        if prescriptions:
            # Table header
            table_data = [
                [cell(h, 'TableHeader') for h in ['#', 'Medicine Name', 'Aushadha Kala', 'Anupana', 'Notes']]
            ]

            # Table rows
            for idx, prescription in enumerate(prescriptions, 1):
                row = [
                    cell(idx),
                    cell(prescription.get('name')),
                    cell((prescription.get('aushadha_kala') or '').replace('_', ' ').title()),
                    cell(prescription.get('anupana')),
                    cell(prescription.get('notes'))
                ]
                table_data.append(row)

            prescription_table = Table(table_data, colWidths=[0.5 * inch, 2 * inch, 1.5 * inch, 1.5 * inch, 2 * inch])
            prescription_table.setStyle(TableStyle([
                ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                ('FONTSIZE', (0, 0), (-1, 0), 10),
                ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
                ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#008080')),
                ('FONTNAME', (0, 1), (-1, -1), 'Helvetica'),
                ('FONTSIZE', (0, 1), (-1, -1), 9),
                ('TEXTCOLOR', (0, 1), (-1, -1), colors.HexColor('#333333')),
                ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
                ('VALIGN', (0, 0), (-1, -1), 'TOP'),
                ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#CCCCCC')),
                ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#F9F9F9')]),
                ('WORDWRAP', (0, 0), (-1, -1), True),
            ]))
            
            elements.append(prescription_table)
        else:
            elements.append(Paragraph("No prescriptions added.", self.styles['CustomBody']))
        
        elements.append(Spacer(1, 0.5 * inch))
        
        # Footer
        footer_text = f"Generated on: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"
        elements.append(Paragraph(footer_text, self.styles['CustomBody']))
        
        # Build PDF
        doc.build(elements)

        # Reset buffer position
        buffer.seek(0)

        return buffer

    def generate_intake_report_pdf(
        self,
        patient_name: str,
        patient_email: str,
        doctor_name: str,
        doctor_qualifications: str,
        consultation_id: str,
        consultation_date: str,
        intake_data: Dict,
        prescriptions: List[Dict]
    ) -> BytesIO:
        """
        Generate an Ayurvedic intake report PDF.

        Args:
            patient_name: Patient's full name
            patient_email: Patient's email
            doctor_name: Doctor's name
            doctor_qualifications: Doctor's qualifications
            consultation_id: Consultation ID
            consultation_date: Consultation date
            intake_data: Structured intake payload with keys:
                vitals, prakriti, vikriti, ashtavidha, assessment,
                panchakarma_notes
            prescriptions: List of prescription dicts with keys:
                name, aushadha_kala, anupana, notes

        Returns:
            BytesIO object containing the PDF data
        """
        buffer = BytesIO()
        doc = SimpleDocTemplate(
            buffer,
            pagesize=letter,
            rightMargin=72,
            leftMargin=72,
            topMargin=72,
            bottomMargin=72
        )

        elements = []
        intake_data = intake_data or {}
        vitals = intake_data.get('vitals') or {}
        assessment = intake_data.get('assessment') or {}
        ashtavidha = intake_data.get('ashtavidha') or {}

        elements.append(Paragraph("Ayurvedic Intake Report", self.styles['CustomTitle']))
        elements.append(Spacer(1, 0.2 * inch))

        def cell(text, style='TableCell'):
            return Paragraph(str(text) if text not in (None, '') else '', self.styles[style])

        # Patient / Doctor / Consultation info
        info_data = [
            [cell('Patient Information', 'TableLabel'), ''],
            [cell('Name:'), cell(patient_name)],
            [cell('Email:'), cell(patient_email or 'N/A')],
            ['', ''],
            [cell('Doctor Information', 'TableLabel'), ''],
            [cell('Name:'), cell(doctor_name)],
            [cell('Qualifications:'), cell(doctor_qualifications or 'N/A')],
            ['', ''],
            [cell('Consultation Details', 'TableLabel'), ''],
            [cell('Consultation ID:'), cell(consultation_id)],
            [cell('Date:'), cell(consultation_date)]
        ]
        info_table = Table(info_data, colWidths=[2 * inch, 4 * inch])
        info_table.setStyle(TableStyle([
            ('FONTNAME', (0, 0), (-1, -1), 'Helvetica'),
            ('FONTSIZE', (0, 0), (-1, -1), 10),
            ('TEXTCOLOR', (0, 0), (-1, -1), colors.HexColor('#333333')),
            ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
            ('VALIGN', (0, 0), (-1, -1), 'TOP'),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#CCCCCC')),
            ('ROWBACKGROUNDS', (0, 0), (0, -1), [colors.HexColor('#F0F0F0')]),
            ('ROWBACKGROUNDS', (0, 4), (4, -1), [colors.HexColor('#F0F0F0')]),
            ('ROWBACKGROUNDS', (0, 8), (8, -1), [colors.HexColor('#F0F0F0')]),
        ]))
        elements.append(info_table)
        elements.append(Spacer(1, 0.3 * inch))

        def add_section(title, rows):
            """Add a titled two-column section; rows = list of (label, value)."""
            elements.append(Paragraph(title, self.styles['CustomHeading']))
            data = [[cell(label, 'TableLabel'), cell(value)] for label, value in rows if value not in (None, '', [], {})]
            if not data:
                elements.append(Paragraph("Not recorded.", self.styles['CustomBody']))
            else:
                table = Table(data, colWidths=[1.8 * inch, 4.2 * inch])
                table.setStyle(TableStyle([
                    ('FONTNAME', (0, 0), (-1, -1), 'Helvetica'),
                    ('FONTSIZE', (0, 0), (-1, -1), 9),
                    ('TEXTCOLOR', (0, 0), (-1, -1), colors.HexColor('#333333')),
                    ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
                    ('VALIGN', (0, 0), (-1, -1), 'TOP'),
                    ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#DDDDDD')),
                    ('ROWBACKGROUNDS', (0, 0), (0, -1), [colors.HexColor('#F7F7F7')]),
                    ('WORDWRAP', (0, 0), (-1, -1), True),
                ]))
                elements.append(table)
            elements.append(Spacer(1, 0.2 * inch))

        def fmt_list(value):
            if isinstance(value, list):
                return ', '.join(str(v) for v in value)
            return str(value) if value else ''

        # Constitution
        add_section("Constitution", [
            ("Prakriti (Birth)", intake_data.get('prakriti')),
            ("Vikriti (Current)", fmt_list(intake_data.get('vikriti'))),
        ])

        # Vitals
        vital_rows = [
            ("Height", f"{vitals['height_cm']} cm" if vitals.get('height_cm') else ''),
            ("Weight", f"{vitals['weight_kg']} kg" if vitals.get('weight_kg') else ''),
            ("BMI", self._calc_bmi(vitals)),
            ("Blood Pressure", f"{vitals['bp_systolic']}/{vitals['bp_diastolic']} mmHg"
                if vitals.get('bp_systolic') and vitals.get('bp_diastolic') else ''),
            ("Pulse", f"{vitals['pulse']} bpm" if vitals.get('pulse') else ''),
            ("Temperature", f"{vitals['temp_value']} {vitals.get('temp_unit', 'F')}"
                if vitals.get('temp_value') else ''),
            ("SpO2", f"{vitals['spo2']}%" if vitals.get('spo2') else ''),
            ("RBS", f"{vitals['rbs']} mg/dL" if vitals.get('rbs') else ''),
            ("Waist", f"{vitals['waist_cm']} cm" if vitals.get('waist_cm') else ''),
            ("Hip", f"{vitals['hip_cm']} cm" if vitals.get('hip_cm') else ''),
        ]
        add_section("Vitals & Anthropometrics", vital_rows)

        # Ashtavidha Pariksha
        av_rows = [(k.capitalize(), fmt_list(v)) for k, v in ashtavidha.items()]
        add_section("Ashtavidha Pariksha (8-Fold Examination)", av_rows)

        # Clinical Assessment
        add_section("Clinical Assessment", [
            ("Agni", assessment.get('agni')),
            ("Koshtha", assessment.get('koshtha')),
            ("Ama", assessment.get('ama')),
            ("Nadi Pariksha", (assessment.get('nadi_pariksha') or '').replace('_', ' ').title()
                if assessment.get('nadi_pariksha') else ''),
            ("Dhatu Involvement", fmt_list(assessment.get('dhatus'))),
            ("Srotas Involvement", fmt_list(assessment.get('srotas'))),
        ])

        # Panchakarma notes
        add_section("Panchakarma / Therapy Notes", [
            ("Notes", intake_data.get('panchakarma_notes')),
        ])

        # Prescriptions
        elements.append(Paragraph("Prescribed Medicines", self.styles['CustomHeading']))
        if prescriptions:
            table_data = [[cell(h, 'TableHeader') for h in ['#', 'Medicine Name', 'Aushadha Kala', 'Anupana', 'Notes']]]
            for idx, rx in enumerate(prescriptions, 1):
                table_data.append([
                    cell(idx),
                    cell(rx.get('name')),
                    cell((rx.get('aushadha_kala') or '').replace('_', ' ').title()),
                    cell(rx.get('anupana')),
                    cell(rx.get('notes'))
                ])
            rx_table = Table(table_data, colWidths=[0.5 * inch, 1.8 * inch, 1.4 * inch, 1.4 * inch, 1.9 * inch])
            rx_table.setStyle(TableStyle([
                ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                ('FONTSIZE', (0, 0), (-1, 0), 10),
                ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
                ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#008080')),
                ('FONTNAME', (0, 1), (-1, -1), 'Helvetica'),
                ('FONTSIZE', (0, 1), (-1, -1), 9),
                ('TEXTCOLOR', (0, 1), (-1, -1), colors.HexColor('#333333')),
                ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
                ('VALIGN', (0, 0), (-1, -1), 'TOP'),
                ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#CCCCCC')),
                ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#F9F9F9')]),
                ('WORDWRAP', (0, 0), (-1, -1), True),
            ]))
            elements.append(rx_table)
        else:
            elements.append(Paragraph("No prescriptions added.", self.styles['CustomBody']))

        elements.append(Spacer(1, 0.5 * inch))
        elements.append(Paragraph(
            f"Generated on: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            self.styles['CustomBody']
        ))

        doc.build(elements)
        buffer.seek(0)
        return buffer

    @staticmethod
    def _calc_bmi(vitals: Dict) -> str:
        try:
            h = float(vitals.get('height_cm') or 0)
            w = float(vitals.get('weight_kg') or 0)
            if h <= 0 or w <= 0:
                return ''
            bmi = w / ((h / 100) ** 2)
            return f"{bmi:.1f} kg/m²"
        except (TypeError, ValueError):
            return ''


# Global instance
pdf_service = PDFService()
