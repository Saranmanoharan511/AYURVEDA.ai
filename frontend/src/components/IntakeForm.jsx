import { useState, useEffect } from 'react';
import apiClient from '../services/api';
import { useToast } from '../contexts/ToastContext';

const PRAKRITI_OPTIONS = [
  'Vata', 'Pitta', 'Kapha', 'Vata-Pitta', 'Pitta-Kapha', 'Vata-Kapha',
  'Tridoshic (Balanced)', 'Not Assessed Yet'
];

const VIKRITI_OPTIONS = [
  'Vata Aggravation', 'Pitta Aggravation', 'Kapha Aggravation', 'Balanced'
];

const AGNI_OPTIONS = ['Sama', 'Vishama', 'Tikshna', 'Manda'];
const KOSHTHA_OPTIONS = ['Mridu', 'Madhyama', 'Krura'];
const AMA_OPTIONS = ['Saama', 'Niraama'];
const NADI_PULSE_OPTIONS = [
  { value: 'VATA', label: 'Vata (Sarpa / snake-like, quick & irregular)' },
  { value: 'PITTA', label: 'Pitta (Manduka / frog-like, bounding & warm)' },
  { value: 'KAPHA', label: 'Kapha (Hamsa / swan-like, slow & steady)' },
  { value: 'SAMA', label: 'Sama (balanced)' }
];
const DHATU_OPTIONS = ['Rasa', 'Rakta', 'Mamsa', 'Meda', 'Asthi', 'Majja', 'Shukra'];
const SROTA_OPTIONS = [
  'Pranavaha', 'Annavaha', 'Ambuvaha', 'Udakavaha', 'Rasavaha', 'Raktavaha',
  'Mamsavaha', 'Medovaha', 'Asthivaha', 'Majjavaha', 'Shukravaha', 'Manovaha'
];

const AUSHADHA_KALA_OPTIONS = [
  { value: 'ABHAKTA', label: 'Abhakta (empty stomach)' },
  { value: 'PRAGBHAKTA', label: 'Pragbhakta (before meals)' },
  { value: 'MADHYABHAKTA', label: 'Madhyabhakta (middle of meals)' },
  { value: 'ADHOBHAKTA', label: 'Adhobhakta (after meals)' },
  { value: 'NISHI', label: 'Nishi (at bedtime)' }
];

const ANUPANA_OPTIONS = [
  'Warm water', 'Honey', 'Ghee', 'Buttermilk (Takra)', 'Milk', 'Other'
];

const ASHTAVIDHA = {
  nadi: ['rapid/thready (Vata)', 'bounding/warm (Pitta)', 'slow/steady (Kapha)', 'normal'],
  mala: ['1-2/day, formed', 'constipated', 'loose/watery', 'mucus present', 'undigested food'],
  mutra: ['clear/pale', 'dark/concentrated', 'burning sensation', 'frequent', 'scanty'],
  jihva: ['white coating', 'yellow coating', 'dark coating', 'cracks', 'teeth marks'],
  shabda: ['clear', 'hoarse', 'weak', 'heavy'],
  sparsha: ['dry/rough', 'warm/moist', 'cool/clammy'],
  drik: ['redness', 'yellowing', 'dryness', 'dullness'],
  akriti: ['thin/lean', 'medium/muscular', 'broad/heavy']
};

const EMPTY_VITALS = {
  height_cm: '', weight_kg: '', bp_systolic: '', bp_diastolic: '', pulse: '',
  temp_value: '', temp_unit: 'F', spo2: '', rbs: '', waist_cm: '', hip_cm: ''
};

const EMPTY_INTAKE = {
  prakriti: '',
  vitals: { ...EMPTY_VITALS },
  vikriti: [],
  ashtavidha: {},
  assessment: { agni: '', koshtha: '', ama: '', nadi_pariksha: '', dhatus: [], srotas: [] },
  panchakarma_notes: ''
};

function bmiOf(vitals) {
  const h = parseFloat(vitals.height_cm);
  const w = parseFloat(vitals.weight_kg);
  if (!h || !w || h <= 0) return null;
  return w / ((h / 100) ** 2);
}

function vitalAlert(key, value, tempUnit) {
  const n = parseFloat(value);
  if (isNaN(n)) return null;
  switch (key) {
    case 'bp_systolic':
      if (n >= 140) return 'red';
      if (n >= 130) return 'amber';
      break;
    case 'bp_diastolic':
      if (n >= 90) return 'red';
      if (n >= 85) return 'amber';
      break;
    case 'pulse':
      if (n < 50 || n > 100) return 'red';
      if (n < 60 || n > 90) return 'amber';
      break;
    case 'spo2':
      if (n < 90) return 'red';
      if (n < 95) return 'amber';
      break;
    case 'rbs':
      if (n >= 200) return 'red';
      if (n > 140) return 'amber';
      break;
    case 'temp_value': {
      const threshold = tempUnit === 'C' ? 37.5 : 99.5;
      return n > threshold ? 'amber' : null;
    }
    default:
      return null;
  }
  return null;
}

function IntakeForm({ consultation, patientPrakriti, onSaved }) {
  const toast = useToast();
  const [intake, setIntake] = useState(EMPTY_INTAKE);
  const [saving, setSaving] = useState(false);
  const [saveMsg, setSaveMsg] = useState(null);
  const [prescriptions, setPrescriptions] = useState([]);
  const [rxForm, setRxForm] = useState({ name: '', aushadha_kala: '', anupana: '', notes: '' });
  const [rxSaving, setRxSaving] = useState(false);

  useEffect(() => {
    if (!consultation) return;
    const saved = consultation.intake_data || {};
    setIntake({
      ...EMPTY_INTAKE,
      ...saved,
      prakriti: saved.prakriti || patientPrakriti || '',
      vitals: { ...EMPTY_VITALS, ...(saved.vitals || {}) },
      ashtavidha: { ...(saved.ashtavidha || {}) },
      assessment: { ...EMPTY_INTAKE.assessment, ...(saved.assessment || {}) }
    });
    setSaveMsg(null);
    fetchPrescriptions();
  }, [consultation?.id, patientPrakriti]);

  const fetchPrescriptions = async () => {
    try {
      const res = await apiClient.get(`/api/v1/clinical/consultations/${consultation.id}/prescriptions`);
      setPrescriptions(res.data || []);
    } catch (err) {
      console.error('Error fetching prescriptions:', err);
    }
  };

  const setVital = (key, value) => {
    setIntake(prev => ({ ...prev, vitals: { ...prev.vitals, [key]: value } }));
  };

  const toggleIn = (list, value) =>
    list.includes(value) ? list.filter(v => v !== value) : [...list, value];

  const toggleAshtavidha = (domain, value) => {
    setIntake(prev => {
      const current = prev.ashtavidha[domain] || [];
      return { ...prev, ashtavidha: { ...prev.ashtavidha, [domain]: toggleIn(current, value) } };
    });
  };

  const setAssessment = (key, value) => {
    setIntake(prev => ({ ...prev, assessment: { ...prev.assessment, [key]: value } }));
  };

  const handleSave = async () => {
    setSaving(true);
    setSaveMsg(null);
    try {
      await apiClient.put(`/api/v1/clinical/consultations/${consultation.id}/intake`, intake);
      setSaveMsg({ type: 'success', text: 'Intake saved successfully' });
      if (onSaved) onSaved();
    } catch (err) {
      setSaveMsg({ type: 'error', text: err.response?.data?.detail || 'Failed to save intake' });
    } finally {
      setSaving(false);
    }
  };

  const handleAddPrescription = async () => {
    if (!rxForm.name.trim()) return;
    setRxSaving(true);
    try {
      await apiClient.post(`/api/v1/clinical/consultations/${consultation.id}/prescriptions`, {
        name: rxForm.name.trim(),
        aushadha_kala: rxForm.aushadha_kala || null,
        anupana: rxForm.anupana || null,
        notes: rxForm.notes || null
      });
      setRxForm({ name: '', aushadha_kala: '', anupana: '', notes: '' });
      fetchPrescriptions();
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Failed to add prescription');
    } finally {
      setRxSaving(false);
    }
  };

  const handleDeletePrescription = async (rxId) => {
    try {
      await apiClient.delete(`/api/v1/clinical/prescriptions/${rxId}`);
      fetchPrescriptions();
    } catch (err) {
      toast.error('Failed to delete prescription');
    }
  };

  const vitals = intake.vitals;
  const bmi = bmiOf(vitals);
  const bmiStatus = bmi == null ? null
    : bmi < 18.5 ? { label: 'Underweight', cls: 'text-amber-600' }
    : bmi < 25 ? { label: 'Normal', cls: 'text-green-700' }
    : bmi < 30 ? { label: 'Overweight', cls: 'text-amber-600' }
    : { label: 'Obese', cls: 'text-red-600' };

  const inputCls = 'w-full border border-gray-300 rounded px-2 py-1 text-sm focus:outline-none focus:ring-1 focus:ring-blue-500';
  const labelCls = 'block text-xs text-gray-600 mb-1';

  const chip = (active, onClick, children, small = false) => (
    <button
      type="button"
      key={typeof children === 'string' ? children : undefined}
      onClick={onClick}
      className={`${small ? 'text-xs px-2 py-1' : 'text-sm px-3 py-1.5'} rounded-full border transition ${
        active ? 'bg-teal-700 text-white border-teal-700' : 'bg-white text-gray-700 border-gray-300 hover:border-teal-500'
      }`}
    >
      {children}
    </button>
  );

  const VITAL_FIELDS = [
    { key: 'bp_systolic', label: 'BP Sys', unit: 'mmHg', placeholder: '120' },
    { key: 'bp_diastolic', label: 'BP Dia', unit: 'mmHg', placeholder: '80' },
    { key: 'pulse', label: 'Pulse', unit: 'bpm', placeholder: '72' },
    { key: 'spo2', label: 'SpO2', unit: '%', placeholder: '98' },
    { key: 'rbs', label: 'RBS', unit: 'mg/dL', placeholder: '110' },
    { key: 'temp_value', label: 'Temp', unit: vitals.temp_unit, placeholder: '98.6' }
  ];

  return (
    <div className="space-y-6">
      {/* Vitals summary bar */}
      <div className="bg-gray-50 rounded-lg p-4">
        <div className="flex items-center justify-between mb-3">
          <h3 className="text-sm font-semibold text-gray-800">Vitals & Anthropometrics</h3>
          {bmi != null && (
            <span className={`text-sm font-semibold ${bmiStatus.cls}`}>
              BMI {bmi.toFixed(1)} — {bmiStatus.label}
            </span>
          )}
        </div>
        <div className="grid grid-cols-3 sm:grid-cols-6 gap-3 mb-3">
          {VITAL_FIELDS.map(f => {
            const alert = vitalAlert(f.key, vitals[f.key], vitals.temp_unit);
            return (
              <div key={f.key}>
                <label className={labelCls}>{f.label} <span className="text-gray-400">({f.unit})</span></label>
                <input
                  type="number" step="any" className={inputCls}
                  value={vitals[f.key]}
                  onChange={e => setVital(f.key, e.target.value)}
                  placeholder={f.placeholder}
                />
                {alert === 'red' && <p className="text-xs text-red-600 mt-0.5">Abnormal</p>}
                {alert === 'amber' && <p className="text-xs text-amber-600 mt-0.5">Borderline</p>}
              </div>
            );
          })}
        </div>
        <div className="grid grid-cols-2 sm:grid-cols-5 gap-3">
          <div>
            <label className={labelCls}>Height (cm)</label>
            <input type="number" step="any" className={inputCls} value={vitals.height_cm}
              onChange={e => setVital('height_cm', e.target.value)} placeholder="170" />
          </div>
          <div>
            <label className={labelCls}>Weight (kg)</label>
            <input type="number" step="any" className={inputCls} value={vitals.weight_kg}
              onChange={e => setVital('weight_kg', e.target.value)} placeholder="68" />
          </div>
          <div>
            <label className={labelCls}>Waist (cm)</label>
            <input type="number" step="any" className={inputCls} value={vitals.waist_cm}
              onChange={e => setVital('waist_cm', e.target.value)} placeholder="85" />
          </div>
          <div>
            <label className={labelCls}>Hip (cm)</label>
            <input type="number" step="any" className={inputCls} value={vitals.hip_cm}
              onChange={e => setVital('hip_cm', e.target.value)} placeholder="95" />
          </div>
          <div>
            <label className={labelCls}>Temp Unit</label>
            <select className={inputCls} value={vitals.temp_unit}
              onChange={e => setVital('temp_unit', e.target.value)}>
              <option value="F">°F</option>
              <option value="C">°C</option>
            </select>
          </div>
        </div>
      </div>

      {/* Prakriti */}
      <div>
        <label className={labelCls}>Prakriti (Birth Constitution)</label>
        <select className={inputCls} value={intake.prakriti}
          onChange={e => setIntake(prev => ({ ...prev, prakriti: e.target.value }))}>
          <option value="">Select prakriti...</option>
          {PRAKRITI_OPTIONS.map(o => <option key={o} value={o}>{o}</option>)}
        </select>
      </div>

      {/* Vikriti */}
      <div>
        <label className={labelCls}>Vikriti (Current Imbalance)</label>
        <div className="flex flex-wrap gap-2">
          {VIKRITI_OPTIONS.map(o =>
            chip(intake.vikriti.includes(o), () =>
              setIntake(prev => ({ ...prev, vikriti: toggleIn(prev.vikriti, o) })), o))}
        </div>
      </div>

      {/* Ashtavidha Pariksha */}
      <div>
        <h3 className="text-sm font-semibold text-gray-800 mb-2">Ashtavidha Pariksha (8-Fold Examination)</h3>
        <div className="space-y-3">
          {Object.entries(ASHTAVIDHA).map(([domain, options]) => (
            <div key={domain} className="bg-gray-50 rounded-lg p-3">
              <p className="text-xs font-medium text-gray-600 capitalize mb-2">{domain}</p>
              <div className="flex flex-wrap gap-1.5">
                {options.map(o =>
                  chip((intake.ashtavidha[domain] || []).includes(o),
                    () => toggleAshtavidha(domain, o), o, true))}
              </div>
            </div>
          ))}
        </div>
      </div>

      {/* Clinical Assessment */}
      <div className="bg-gray-50 rounded-lg p-4 space-y-4">
        <h3 className="text-sm font-semibold text-gray-800">Clinical Assessment</h3>
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
          <div>
            <label className={labelCls}>Agni</label>
            <select className={inputCls} value={intake.assessment.agni}
              onChange={e => setAssessment('agni', e.target.value)}>
              <option value="">Select...</option>
              {AGNI_OPTIONS.map(o => <option key={o} value={o}>{o}</option>)}
            </select>
          </div>
          <div>
            <label className={labelCls}>Koshtha</label>
            <select className={inputCls} value={intake.assessment.koshtha}
              onChange={e => setAssessment('koshtha', e.target.value)}>
              <option value="">Select...</option>
              {KOSHTHA_OPTIONS.map(o => <option key={o} value={o}>{o}</option>)}
            </select>
          </div>
          <div>
            <label className={labelCls}>Ama</label>
            <select className={inputCls} value={intake.assessment.ama}
              onChange={e => setAssessment('ama', e.target.value)}>
              <option value="">Select...</option>
              {AMA_OPTIONS.map(o => <option key={o} value={o}>{o}</option>)}
            </select>
          </div>
          <div>
            <label className={labelCls}>Nadi Pariksha</label>
            <select className={inputCls} value={intake.assessment.nadi_pariksha}
              onChange={e => setAssessment('nadi_pariksha', e.target.value)}>
              <option value="">Select...</option>
              {NADI_PULSE_OPTIONS.map(o => <option key={o.value} value={o.value}>{o.label}</option>)}
            </select>
          </div>
        </div>
        <div>
          <label className={labelCls}>Dhatu Involvement</label>
          <div className="flex flex-wrap gap-2">
            {DHATU_OPTIONS.map(o =>
              chip(intake.assessment.dhatus.includes(o), () =>
                setAssessment('dhatus', toggleIn(intake.assessment.dhatus, o)), o, true))}
          </div>
        </div>
        <div>
          <label className={labelCls}>Srotas Involvement</label>
          <div className="flex flex-wrap gap-1.5">
            {SROTA_OPTIONS.map(o =>
              chip(intake.assessment.srotas.includes(o), () =>
                setAssessment('srotas', toggleIn(intake.assessment.srotas, o)), o, true))}
          </div>
        </div>
      </div>

      {/* Prescriptions */}
      <div className="border border-gray-200 rounded-lg p-4">
        <h3 className="text-sm font-semibold text-gray-800 mb-3">Prescriptions</h3>
        {prescriptions.length > 0 && (
          <table className="w-full text-sm mb-4">
            <thead>
              <tr className="text-left text-xs text-gray-500 border-b">
                <th className="pb-2 pr-2">Medicine</th>
                <th className="pb-2 pr-2">Aushadha Kala</th>
                <th className="pb-2 pr-2">Anupana</th>
                <th className="pb-2 pr-2">Notes</th>
                <th className="pb-2"></th>
              </tr>
            </thead>
            <tbody>
              {prescriptions.map(rx => (
                <tr key={rx.id} className="border-b border-gray-100">
                  <td className="py-2 pr-2 font-medium text-gray-800">{rx.name}</td>
                  <td className="py-2 pr-2 text-gray-600">{(rx.aushadha_kala || '').replace(/_/g, ' ')}</td>
                  <td className="py-2 pr-2 text-gray-600">{rx.anupana || '—'}</td>
                  <td className="py-2 pr-2 text-gray-600">{rx.notes || '—'}</td>
                  <td className="py-2 text-right">
                    <button onClick={() => handleDeletePrescription(rx.id)}
                      className="text-xs text-red-500 hover:text-red-700">Remove</button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
        <div className="grid grid-cols-1 sm:grid-cols-4 gap-2 items-end">
          <div className="sm:col-span-2">
            <label className={labelCls}>Medicine name</label>
            <input className={inputCls} value={rxForm.name}
              onChange={e => setRxForm(f => ({ ...f, name: e.target.value }))}
              placeholder="e.g. Triphala Churna" />
          </div>
          <div>
            <label className={labelCls}>Aushadha Kala</label>
            <select className={inputCls} value={rxForm.aushadha_kala}
              onChange={e => setRxForm(f => ({ ...f, aushadha_kala: e.target.value }))}>
              <option value="">Select...</option>
              {AUSHADHA_KALA_OPTIONS.map(o => <option key={o.value} value={o.value}>{o.label}</option>)}
            </select>
          </div>
          <div>
            <label className={labelCls}>Anupana</label>
            <select className={inputCls} value={rxForm.anupana}
              onChange={e => setRxForm(f => ({ ...f, anupana: e.target.value }))}>
              <option value="">Select...</option>
              {ANUPANA_OPTIONS.map(o => <option key={o} value={o}>{o}</option>)}
            </select>
          </div>
        </div>
        <div className="flex items-center gap-3 mt-2">
          <input className={`${inputCls} flex-1`} value={rxForm.notes}
            onChange={e => setRxForm(f => ({ ...f, notes: e.target.value }))}
            placeholder="Dosage notes (optional)" />
          <button onClick={handleAddPrescription} disabled={rxSaving || !rxForm.name.trim()}
            className="bg-teal-700 hover:bg-teal-800 disabled:bg-gray-300 text-white px-4 py-1.5 rounded text-sm font-medium transition">
            Add
          </button>
        </div>
      </div>

      {/* Panchakarma notes */}
      <div>
        <label className={labelCls}>Panchakarma / Therapy Notes</label>
        <textarea className={`${inputCls} h-20`} value={intake.panchakarma_notes}
          onChange={e => setIntake(prev => ({ ...prev, panchakarma_notes: e.target.value }))}
          placeholder="Therapy plan, procedures, schedules..." />
      </div>

      {/* Save */}
      <div className="flex items-center gap-3 pt-2">
        <button onClick={handleSave} disabled={saving}
          className="bg-blue-700 hover:bg-blue-800 disabled:bg-gray-300 text-white px-6 py-2 rounded-lg text-sm font-medium transition">
          {saving ? 'Saving...' : 'Save Intake'}
        </button>
        {saveMsg && (
          <span className={`text-sm ${saveMsg.type === 'success' ? 'text-green-700' : 'text-red-600'}`}>
            {saveMsg.text}
          </span>
        )}
      </div>
    </div>
  );
}

export default IntakeForm;
