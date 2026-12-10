import { useState, useEffect } from 'react';
import apiClient from '../services/api';

const REPORT_TYPES = [
  { value: 'medical_report', label: 'Medical Report' },
  { value: 'lab_results', label: 'Lab Results' },
  { value: 'treatment_plan', label: 'Treatment Plan' },
  { value: 'follow_up_note', label: 'Follow-up Note' },
  { value: 'other', label: 'Other' }
];

const labelCls = 'block text-xs text-gray-500 mb-1';

function formatDateTime(dateString) {
  if (!dateString) return '';
  return new Date(dateString).toLocaleString('en-US', {
    year: 'numeric', month: 'short', day: 'numeric',
    hour: 'numeric', minute: '2-digit'
  });
}

export function SummaryView({ consultation }) {
  const intake = consultation?.intake_data;
  const [prescriptions, setPrescriptions] = useState([]);

  useEffect(() => {
    if (!consultation?.id) return;
    apiClient.get(`/api/v1/clinical/consultations/${consultation.id}/prescriptions`)
      .then(res => setPrescriptions(res.data || []))
      .catch(err => console.error('Error fetching prescriptions:', err));
  }, [consultation?.id]);

  if (!intake || Object.keys(intake).length === 0) {
    return <p className="text-gray-500 text-sm py-6 text-center">No intake data saved for this consultation.</p>;
  }

  const vitals = intake.vitals || {};
  const assessment = intake.assessment || {};
  const ashtavidha = intake.ashtavidha || {};

  const vitalItems = [
    ['Height', vitals.height_cm ? `${vitals.height_cm} cm` : ''],
    ['Weight', vitals.weight_kg ? `${vitals.weight_kg} kg` : ''],
    ['BP', vitals.bp_systolic && vitals.bp_diastolic ? `${vitals.bp_systolic}/${vitals.bp_diastolic} mmHg` : ''],
    ['Pulse', vitals.pulse ? `${vitals.pulse} bpm` : ''],
    ['Temp', vitals.temp_value ? `${vitals.temp_value} °${vitals.temp_unit || 'F'}` : ''],
    ['SpO2', vitals.spo2 ? `${vitals.spo2}%` : ''],
    ['RBS', vitals.rbs ? `${vitals.rbs} mg/dL` : ''],
    ['Waist', vitals.waist_cm ? `${vitals.waist_cm} cm` : ''],
    ['Hip', vitals.hip_cm ? `${vitals.hip_cm} cm` : '']
  ].filter(([, v]) => v);

  const Section = ({ title, children }) => (
    <div className="mb-4">
      <h4 className="text-xs font-semibold text-teal-800 uppercase tracking-wide mb-1.5">{title}</h4>
      {children}
    </div>
  );

  const Row = ({ k, v }) => (
    <div className="flex justify-between text-xs py-1 border-b border-gray-100">
      <span className="text-gray-500">{k}</span>
      <span className="text-gray-800 font-medium text-right">{v}</span>
    </div>
  );

  const chipList = (items) => (
    <div className="flex flex-wrap gap-1">
      {(items || []).map(i => (
        <span key={i} className="text-xs bg-teal-50 text-teal-800 border border-teal-200 rounded-full px-2 py-0.5">{i}</span>
      ))}
    </div>
  );

  return (
    <div className="text-sm">
      <Section title="Constitution">
        {intake.prakriti && <Row k="Prakriti" v={intake.prakriti} />}
        {intake.vikriti?.length > 0 && <Row k="Vikriti" v={intake.vikriti.join(', ')} />}
      </Section>

      {vitalItems.length > 0 && (
        <Section title="Vitals">
          <div className="grid grid-cols-2 gap-x-4">
            {vitalItems.map(([k, v]) => <Row key={k} k={k} v={v} />)}
          </div>
        </Section>
      )}

      {Object.keys(ashtavidha).length > 0 && (
        <Section title="Ashtavidha Pariksha">
          {Object.entries(ashtavidha).map(([domain, vals]) => (
            vals?.length > 0 && (
              <div key={domain} className="mb-1.5">
                <p className="text-xs text-gray-500 capitalize">{domain}</p>
                {chipList(vals)}
              </div>
            )
          ))}
        </Section>
      )}

      <Section title="Clinical Assessment">
        {assessment.agni && <Row k="Agni" v={assessment.agni} />}
        {assessment.koshtha && <Row k="Koshtha" v={assessment.koshtha} />}
        {assessment.ama && <Row k="Ama" v={assessment.ama} />}
        {assessment.nadi_pariksha && <Row k="Nadi Pariksha" v={assessment.nadi_pariksha.replace(/_/g, ' ')} />}
        {assessment.dhatus?.length > 0 && <Row k="Dhatu" v={assessment.dhatus.join(', ')} />}
        {assessment.srotas?.length > 0 && <Row k="Srotas" v={assessment.srotas.join(', ')} />}
      </Section>

      {intake.panchakarma_notes && (
        <Section title="Panchakarma / Therapy Notes">
          <p className="text-xs text-gray-700 whitespace-pre-wrap">{intake.panchakarma_notes}</p>
        </Section>
      )}

      <Section title={`Prescriptions (${prescriptions.length})`}>
        {prescriptions.length === 0 ? (
          <p className="text-xs text-gray-400">None</p>
        ) : (
          <table className="w-full text-xs">
            <thead>
              <tr className="text-left text-gray-500 border-b">
                <th className="pb-1 pr-2">Medicine</th>
                <th className="pb-1 pr-2">Aushadha Kala</th>
                <th className="pb-1 pr-2">Anupana</th>
                <th className="pb-1">Notes</th>
              </tr>
            </thead>
            <tbody>
              {prescriptions.map(rx => (
                <tr key={rx.id} className="border-b border-gray-100">
                  <td className="py-1 pr-2 font-medium text-gray-800">{rx.name}</td>
                  <td className="py-1 pr-2 text-gray-600">{(rx.aushadha_kala || '').replace(/_/g, ' ') || '—'}</td>
                  <td className="py-1 pr-2 text-gray-600">{rx.anupana || '—'}</td>
                  <td className="py-1 text-gray-600">{rx.notes || '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Section>
    </div>
  );
}

function formatDate(dateString) {
  if (!dateString) return 'N/A';
  return new Date(dateString).toLocaleDateString('en-US', {
    year: 'numeric', month: 'short', day: 'numeric'
  });
}

function AttachReportModal({ consultation, patient, reportType, setReportType, file, setFile, attaching, onConfirm, onClose }) {
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40">
      <div className="glass rounded-lg shadow-xl w-full max-w-md p-6">
        <h3 className="text-base font-semibold text-blue-800 mb-4">Attach Report</h3>

        <div className="bg-gray-50 rounded-lg p-3 mb-4 text-sm">
          <div className="flex justify-between py-1">
            <span className="text-gray-500">Patient</span>
            <span className="font-medium text-gray-800">{patient?.full_name || 'N/A'}</span>
          </div>
          <div className="flex justify-between py-1">
            <span className="text-gray-500">Client ID</span>
            <span className="font-medium text-gray-800">{patient?.client_id || 'N/A'}</span>
          </div>
          <div className="flex justify-between py-1">
            <span className="text-gray-500">Consultation Date</span>
            <span className="font-medium text-gray-800">
              {consultation?.appointment?.scheduled_date
                ? formatDate(consultation.appointment.scheduled_date)
                : formatDate(consultation?.created_at)}
            </span>
          </div>
        </div>

        <div className="mb-4">
          <label className={labelCls}>Report Type</label>
          <select value={reportType} onChange={e => setReportType(e.target.value)}
            className="w-full border border-gray-300 rounded px-2 py-1.5 text-sm focus:outline-none focus:ring-1 focus:ring-blue-500">
            {REPORT_TYPES.map(t => <option key={t.value} value={t.value}>{t.label}</option>)}
          </select>
        </div>

        <div className="mb-5">
          <label className={labelCls}>Report File</label>
          <input type="file" accept=".pdf,.jpg,.jpeg,.png,.doc,.docx"
            onChange={e => setFile(e.target.files?.[0] || null)}
            className="w-full text-sm text-gray-600 file:mr-3 file:py-1.5 file:px-3 file:rounded file:border-0 file:bg-teal-50 file:text-teal-800 file:text-sm file:font-medium hover:file:bg-teal-100" />
          <p className="mt-1 text-xs text-gray-400">PDF, JPG, PNG, DOC, DOCX</p>
          {file && (
            <p className="mt-1.5 text-xs text-gray-600">
              Selected: <span className="font-medium">{file.name}</span> ({(file.size / 1024 / 1024).toFixed(2)} MB)
            </p>
          )}
        </div>

        <div className="flex gap-3">
          <button onClick={onClose} disabled={attaching}
            className="flex-1 border border-gray-300 text-gray-600 py-2 rounded-lg text-sm font-medium hover:bg-gray-50 transition">
            Cancel
          </button>
          <button onClick={onConfirm} disabled={attaching || !file}
            className="flex-1 bg-teal-700 hover:bg-teal-800 disabled:bg-gray-300 text-white py-2 rounded-lg text-sm font-medium transition">
            {attaching ? 'Attaching...' : 'Attach Report'}
          </button>
        </div>
      </div>
    </div>
  );
}

function ReportsView({ consultation, patientId, patient, refreshKey }) {
  const [reports, setReports] = useState([]);
  const [rxDocs, setRxDocs] = useState([]);
  const [loading, setLoading] = useState(true);
  const [selected, setSelected] = useState({ reports: new Set(), rxdocs: new Set() });
  const [attaching, setAttaching] = useState(false);
  const [sending, setSending] = useState(false);
  const [showAttachModal, setShowAttachModal] = useState(false);
  const [reportType, setReportType] = useState('medical_report');
  const [file, setFile] = useState(null);
  const [message, setMessage] = useState(null);

  const fetchDocuments = async () => {
    try {
      setLoading(true);
      const [reportsRes, rxRes] = await Promise.all([
        apiClient.get(`/api/v1/clinical/consultations/${consultation.id}/reports`),
        apiClient.get(`/api/v1/clinical/consultations/${consultation.id}/prescription-documents`)
      ]);
      setReports(reportsRes.data || []);
      setRxDocs(rxRes.data || []);
      setSelected({ reports: new Set(), rxdocs: new Set() });
    } catch (err) {
      console.error('Error fetching documents:', err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (consultation?.id) fetchDocuments();
  }, [consultation?.id, refreshKey]);

  const allItems = [
    ...reports.map(r => ({ kind: 'report', id: r.id, name: r.original_filename, subtype: r.report_type, date: r.uploaded_at, url: r.download_url })),
    ...rxDocs.map(d => ({ kind: 'rxdoc', id: d.id, name: d.original_filename, subtype: 'prescription', date: d.generated_at, url: d.download_url }))
  ];

  const isChecked = (item) =>
    item.kind === 'report' ? selected.reports.has(item.id) : selected.rxdocs.has(item.id);

  const toggle = (item) => {
    setSelected(prev => {
      const key = item.kind === 'report' ? 'reports' : 'rxdocs';
      const next = new Set(prev[key]);
      if (next.has(item.id)) next.delete(item.id); else next.add(item.id);
      return { ...prev, [key]: next };
    });
  };

  const allSelected = allItems.length > 0 && allItems.every(isChecked);
  const toggleAll = () => {
    if (allSelected) {
      setSelected({ reports: new Set(), rxdocs: new Set() });
    } else {
      setSelected({
        reports: new Set(reports.map(r => r.id)),
        rxdocs: new Set(rxDocs.map(d => d.id))
      });
    }
  };

  const handleAttach = async () => {
    if (!file) return;

    setAttaching(true);
    setMessage(null);
    try {
      // Step 1: create report record + presigned upload URL
      const res = await apiClient.post('/api/v1/documents/reports', {
        consultation_id: consultation.id,
        patient_id: patientId,
        report_type: reportType,
        original_filename: file.name,
        content_type: file.type || 'application/octet-stream',
        file_size: file.size
      });
      const { report_id, upload_url } = res.data;

      // Step 2: upload file to S3
      const putRes = await fetch(upload_url, {
        method: 'PUT',
        body: file,
        headers: { 'Content-Type': file.type || 'application/octet-stream' }
      });
      if (!putRes.ok) throw new Error('S3 upload failed');

      // Step 3: confirm -> triggers AI document processing / RAG
      await apiClient.post(`/api/v1/documents/reports/${report_id}/confirm`);

      setMessage({ type: 'success', text: 'Report attached and queued for AI processing' });
      setShowAttachModal(false);
      setFile(null);
      setReportType('medical_report');
      fetchDocuments();
    } catch (err) {
      setMessage({ type: 'error', text: err.response?.data?.detail || err.message || 'Failed to attach report' });
    } finally {
      setAttaching(false);
    }
  };

  const handleSend = async () => {
    const reportIds = [...selected.reports];
    const rxDocIds = [...selected.rxdocs];
    if (reportIds.length === 0 && rxDocIds.length === 0) {
      setMessage({ type: 'error', text: 'Select at least one document to send' });
      return;
    }
    setSending(true);
    setMessage(null);
    try {
      const res = await apiClient.post(
        `/api/v1/clinical/consultations/${consultation.id}/send-documents`,
        { report_ids: reportIds, prescription_document_ids: rxDocIds }
      );
      setMessage({ type: 'success', text: res.data.message || 'Documents sent successfully' });
      setSelected({ reports: new Set(), rxdocs: new Set() });
    } catch (err) {
      setMessage({ type: 'error', text: err.response?.data?.detail || 'Failed to send documents' });
    } finally {
      setSending(false);
    }
  };

  if (loading) {
    return <p className="text-gray-500 text-sm text-center py-6">Loading documents...</p>;
  }

  return (
    <div className="flex flex-col h-full">
      {/* Toolbar */}
      <div className="flex items-center justify-between mb-3">
        <label className="flex items-center gap-2 text-xs text-gray-600">
          <input type="checkbox" checked={allSelected} onChange={toggleAll}
            className="rounded border-gray-300" />
          Select all
        </label>
        <button onClick={() => { setFile(null); setShowAttachModal(true); }} disabled={attaching}
          className="text-xs bg-teal-700 hover:bg-teal-800 disabled:bg-gray-300 text-white px-3 py-1.5 rounded font-medium transition">
          {attaching ? 'Attaching...' : 'Attach Report'}
        </button>
      </div>

      {message && (
        <p className={`text-xs mb-2 ${message.type === 'success' ? 'text-green-700' : 'text-red-600'}`}>{message.text}</p>
      )}

      {/* Document list */}
      <div className="flex-1 overflow-y-auto space-y-2">
        {allItems.length === 0 ? (
          <p className="text-gray-500 text-sm text-center py-6">No documents for this consultation yet.</p>
        ) : (
          allItems.map(item => (
            <div key={`${item.kind}-${item.id}`}
              className="flex items-center gap-2 border border-gray-200 rounded-lg p-2.5 hover:border-teal-400 transition">
              <input type="checkbox" checked={isChecked(item)} onChange={() => toggle(item)}
                className="rounded border-gray-300 shrink-0" />
              <div className="flex-1 min-w-0">
                <p className="text-xs font-medium text-gray-800 truncate">{item.name}</p>
                <p className="text-xs text-gray-500">
                  {item.subtype?.replace(/_/g, ' ')}{item.date ? ` • ${formatDateTime(item.date)}` : ''}
                </p>
              </div>
              {item.url && (
                <a href={item.url} target="_blank" rel="noopener noreferrer"
                  className="text-xs text-blue-600 hover:text-blue-800 shrink-0">View</a>
              )}
            </div>
          ))
        )}
      </div>

      {/* Send button */}
      <button onClick={handleSend} disabled={sending}
        className="mt-3 w-full bg-blue-700 hover:bg-blue-800 disabled:bg-gray-300 text-white py-2 rounded-lg text-sm font-medium transition">
        {sending ? 'Sending...' : `Send Documents (${selected.reports.size + selected.rxdocs.size})`}
      </button>

      {showAttachModal && (
        <AttachReportModal
          consultation={consultation}
          patient={patient}
          reportType={reportType}
          setReportType={setReportType}
          file={file}
          setFile={setFile}
          attaching={attaching}
          onConfirm={handleAttach}
          onClose={() => { if (!attaching) setShowAttachModal(false); }}
        />
      )}
    </div>
  );
}

function ConsultationRecords({ consultation, patientId, patient, refreshKey }) {
  const [tab, setTab] = useState('summary');
  const [reportsMounted, setReportsMounted] = useState(false);

  useEffect(() => {
    setTab('summary');
  }, [consultation?.id]);

  // Mount ReportsView on first visit to the tab, then keep it mounted (hidden)
  // so switching tabs doesn't refetch the documents every time
  useEffect(() => {
    if (tab === 'reports') setReportsMounted(true);
  }, [tab]);

  return (
    <div className="flex flex-col h-full">
      <div className="flex border-b border-gray-200 mb-3">
        {['summary', 'reports'].map(t => (
          <button key={t} onClick={() => setTab(t)}
            className={`px-3 py-1.5 text-xs font-medium capitalize transition ${
              tab === t ? 'text-teal-700 border-b-2 border-teal-700' : 'text-gray-500 hover:text-gray-700'
            }`}>
            {t === 'summary' ? 'Consultation Summary' : 'Reports'}
          </button>
        ))}
      </div>
      <div className="flex-1 overflow-y-auto">
        {tab === 'summary' && <SummaryView consultation={consultation} />}
        {reportsMounted && (
          <div className={tab === 'reports' ? 'h-full' : 'hidden'}>
            <ReportsView consultation={consultation} patientId={patientId} patient={patient} refreshKey={refreshKey} />
          </div>
        )}
      </div>
    </div>
  );
}

export default ConsultationRecords;
