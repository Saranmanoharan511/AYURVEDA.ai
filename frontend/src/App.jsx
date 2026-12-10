import { BrowserRouter as Router, Routes, Route } from 'react-router-dom'
import { AuthProvider } from './contexts/AuthContext'
import { ToastProvider } from './contexts/ToastContext'
import ProtectedRoute from './components/ProtectedRoute'
import PublicHome from './pages/public/PublicHome'
import PatientDashboard from './pages/patient/Dashboard'
import PatientRegister from './pages/patient/Register'
import PatientLogin from './pages/patient/Login'
import BookConsultation from './pages/patient/BookConsultation'
import DoctorDashboard from './pages/doctor/Dashboard'
import PatientDetail from './pages/doctor/PatientDetail'
import DoctorLogin from './pages/doctor/Login'
import ClientSearch from './pages/doctor/ClientSearch'
import AdminDashboard from './pages/admin/Dashboard'
import AdminLogin from './pages/admin/Login'

function App() {
  return (
    <AuthProvider>
      <ToastProvider>
      <Router>
        <Routes>
          {/* Public routes */}
          <Route path="/" element={<PublicHome />} />
          
          {/* Patient routes */}
          <Route path="/patient/register" element={<PatientRegister />} />
          <Route path="/patient/login" element={<PatientLogin />} />
          <Route 
            path="/patient/dashboard" 
            element={
              <ProtectedRoute allowedRoles={['patient']}>
                <PatientDashboard />
              </ProtectedRoute>
            } 
          />
          <Route 
            path="/patient/book-consultation" 
            element={
              <ProtectedRoute allowedRoles={['patient']}>
                <BookConsultation />
              </ProtectedRoute>
            } 
          />
          
          {/* Doctor routes */}
          <Route path="/doctor/login" element={<DoctorLogin />} />
          <Route 
            path="/doctor/dashboard" 
            element={
              <ProtectedRoute allowedRoles={['doctor']}>
                <DoctorDashboard />
              </ProtectedRoute>
            } 
          />
          <Route
            path="/doctor/patient/:patientId"
            element={
              <ProtectedRoute allowedRoles={['doctor']}>
                <PatientDetail />
              </ProtectedRoute>
            }
          />
          <Route 
            path="/doctor/client-search" 
            element={
              <ProtectedRoute allowedRoles={['doctor']}>
                <ClientSearch />
              </ProtectedRoute>
            } 
          />
          
          {/* Admin routes */}
          <Route path="/admin/login" element={<AdminLogin />} />
          <Route 
            path="/admin/dashboard" 
            element={
              <ProtectedRoute allowedRoles={['admin']}>
                <AdminDashboard />
              </ProtectedRoute>
            } 
          />
        </Routes>
      </Router>
      </ToastProvider>
    </AuthProvider>
  )
}

export default App
