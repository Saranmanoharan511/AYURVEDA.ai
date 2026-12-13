import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { useAuth } from '../../contexts/AuthContext';
import loginBg from '../../assets/loginpagebackground.jpeg';

const ROLES = {
  patient: {
    label: 'Patient',
    title: 'Patient Login',
    subtitle: 'Welcome back! Please sign in to your account',
    placeholder: 'you@example.com',
    dashboard: '/patient/dashboard',
    accent: 'teal',
    icon: (
      <svg className="w-8 h-8" fill="none" stroke="currentColor" viewBox="0 0 24 24">
        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M16 7a4 4 0 11-8 0 4 4 0 018 0zM12 14a7 7 0 00-7 7h14a7 7 0 00-7-7z"></path>
      </svg>
    ),
    showSignup: true,
  },
  doctor: {
    label: 'Doctor',
    title: 'Doctor Login',
    subtitle: 'Access your practitioner dashboard',
    placeholder: 'doctor@example.com',
    dashboard: '/doctor/dashboard',
    accent: 'teal',
    icon: (
      <svg className="w-8 h-8" fill="none" stroke="currentColor" viewBox="0 0 24 24">
        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M4.318 6.318a4.5 4.5 0 000 6.364L12 20.364l7.682-7.682a4.5 4.5 0 00-6.364-6.364L12 7.636l-1.318-1.318a4.5 4.5 0 00-6.364 0z"></path>
        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M9 12h6"></path>
      </svg>
    ),
    showSignup: false,
  },
  admin: {
    label: 'Admin',
    title: 'Admin Login',
    subtitle: 'Access system administration',
    placeholder: 'admin@example.com',
    dashboard: '/admin/dashboard',
    accent: 'violet',
    icon: (
      <svg className="w-8 h-8" fill="none" stroke="currentColor" viewBox="0 0 24 24">
        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M10.325 4.317c.426-1.756 2.924-1.756 3.35 0a1.724 1.724 0 002.573 1.066c1.543-.94 3.31.826 2.37 2.37a1.724 1.724 0 001.065 2.572c1.756.426 1.756 2.924 0 3.35a1.724 1.724 0 00-1.066 2.573c.94 1.543-.826 3.31-2.37 2.37a1.724 1.724 0 00-2.572 1.065c-.426 1.756-2.924 1.756-3.35 0a1.724 1.724 0 00-2.573-1.066c-1.543.94-3.31-.826-2.37-2.37a1.724 1.724 0 00-1.065-2.572c-1.756-.426-1.756-2.924 0-3.35a1.724 1.724 0 001.066-2.573c-.94-1.543.826-3.31 2.37-2.37.996.608 2.296.07 2.572-1.065z"></path>
        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M15 12a3 3 0 11-6 0 3 3 0 016 0z"></path>
      </svg>
    ),
    showSignup: false,
  },
};

const ACCENT = {
  teal: {
    chip: 'bg-teal-100 text-teal-700',
    title: 'text-teal-800',
    ring: 'focus:ring-teal-500',
    link: 'text-teal-600 hover:text-teal-700',
    button: 'bg-teal-700 hover:bg-teal-800 focus:ring-teal-500',
    tabActive: 'bg-teal-700 text-white',
  },
  violet: {
    chip: 'bg-violet-100 text-violet-700',
    title: 'text-violet-800',
    ring: 'focus:ring-violet-500',
    link: 'text-violet-600 hover:text-violet-700',
    button: 'bg-violet-600 hover:bg-violet-700 focus:ring-violet-500',
    tabActive: 'bg-violet-600 text-white',
  },
};

function PublicHome() {
  const navigate = useNavigate();
  const { login } = useAuth();
  const [role, setRole] = useState('patient');

  const [formData, setFormData] = useState({ email: '', password: '' });
  const [errors, setErrors] = useState({});
  const [loading, setLoading] = useState(false);
  const [message, setMessage] = useState({ type: '', text: '' });

  const config = ROLES[role];
  const accent = ACCENT[config.accent];

  const handleRoleChange = (newRole) => {
    setRole(newRole);
    setFormData({ email: '', password: '' });
    setErrors({});
    setMessage({ type: '', text: '' });
  };

  const handleChange = (e) => {
    const { name, value } = e.target;
    setFormData(prev => ({ ...prev, [name]: value }));
    setErrors(prev => ({ ...prev, [name]: '' }));
  };

  const validateForm = () => {
    const newErrors = {};

    if (!formData.email) {
      newErrors.email = 'Email is required';
    } else if (!/\S+@\S+\.\S+/.test(formData.email)) {
      newErrors.email = 'Email is invalid';
    }

    if (!formData.password) {
      newErrors.password = 'Password is required';
    }

    setErrors(newErrors);
    return Object.keys(newErrors).length === 0;
  };

  const handleSubmit = async (e) => {
    e.preventDefault();

    if (!validateForm()) {
      return;
    }

    setLoading(true);
    setMessage({ type: '', text: '' });

    const result = await login(formData, role);

    setLoading(false);

    if (result.success) {
      setMessage({ type: 'success', text: 'Login successful! Redirecting...' });
      setTimeout(() => {
        navigate(config.dashboard, { replace: true });
      }, 1000);
    } else {
      setMessage({ type: 'error', text: result.message });
    }
  };

  return (
    <div
      className="min-h-screen flex relative overflow-hidden"
      style={{ backgroundImage: `url(${loginBg})`, backgroundSize: 'cover', backgroundPosition: 'center', backgroundAttachment: 'fixed' }}
    >
      <div className="absolute inset-0 bg-teal-950/60"></div>
      {/* Left: branding over background image */}
      <div className="hidden lg:flex lg:w-1/2 flex-col justify-center px-12 xl:px-20 relative">
        <div>
        <h1 className="text-7xl font-bold text-white mb-4">AGAMITRA AI</h1>
        <p className="text-3xl text-teal-100 mb-10">
          AI-Assisted Ayurveda Consultation Platform
        </p>
        <ul className="space-y-4 text-teal-50 text-xl">
          <li className="flex items-center space-x-3">
            <span className="w-2 h-2 rounded-full bg-teal-300"></span>
            <span>Book and manage consultations with Ayurvedic practitioners</span>
          </li>
          <li className="flex items-center space-x-3">
            <span className="w-2 h-2 rounded-full bg-teal-300"></span>
            <span>AI-powered clinical assistance for doctors</span>
          </li>
          <li className="flex items-center space-x-3">
            <span className="w-2 h-2 rounded-full bg-teal-300"></span>
            <span>Reports, prescriptions, and health records in one place</span>
          </li>
        </ul>
        </div>
      </div>

      {/* Right: login card */}
      <div className="w-full lg:w-1/2 flex items-center justify-center p-4 sm:p-8 relative">
        <div className="max-w-md w-full glass rounded-lg shadow-xl p-6 relative">
          {/* Role toggle */}
          <div className="flex rounded-md bg-stone-100 p-1 mb-6">
            {Object.entries(ROLES).map(([key, cfg]) => (
              <button
                key={key}
                type="button"
                data-testid={`login-role-${key}`}
                onClick={() => handleRoleChange(key)}
                className={`flex-1 py-2 text-sm font-medium rounded transition ${
                  role === key
                    ? `${accent.tabActive} shadow-sm`
                    : 'text-stone-600 hover:text-stone-800'
                }`}
              >
                {cfg.label}
              </button>
            ))}
          </div>

          <div className="text-center mb-6">
            <div className={`inline-flex items-center justify-center w-14 h-14 ${accent.chip} rounded-full mb-3`}>
              {config.icon}
            </div>
            <h2 data-testid="login-title" className={`text-xl font-bold ${accent.title}`}>{config.title}</h2>
            <p className="text-stone-600 mt-1 text-sm">{config.subtitle}</p>
          </div>

          {message.text && (
            <div className={`mb-4 p-3 rounded-md text-sm ${
              message.type === 'success'
                ? 'bg-green-50 text-green-800 border border-green-200'
                : 'bg-red-50 text-red-800 border border-red-200'
            }`}>
              {message.text}
            </div>
          )}

          <form onSubmit={handleSubmit} className="space-y-4">
            <div>
              <label htmlFor="email" className="block text-sm font-medium text-stone-700 mb-1.5">
                Email Address
              </label>
              <input
                type="email"
                id="email"
                name="email"
                data-testid="login-email"
                value={formData.email}
                onChange={handleChange}
                className={`w-full px-3 py-2.5 border rounded-md text-sm focus:outline-none focus:ring-2 ${accent.ring} ${
                  errors.email ? 'border-red-500' : 'border-stone-300'
                }`}
                placeholder={config.placeholder}
              />
              {errors.email && <p className="mt-1 text-sm text-red-600">{errors.email}</p>}
            </div>

            <div>
              <label htmlFor="password" className="block text-sm font-medium text-stone-700 mb-1.5">
                Password
              </label>
              <input
                type="password"
                id="password"
                name="password"
                data-testid="login-password"
                value={formData.password}
                onChange={handleChange}
                className={`w-full px-3 py-2.5 border rounded-md text-sm focus:outline-none focus:ring-2 ${accent.ring} ${
                  errors.password ? 'border-red-500' : 'border-stone-300'
                }`}
                placeholder="••••••••"
              />
              {errors.password && <p className="mt-1 text-sm text-red-600">{errors.password}</p>}
            </div>

            <div className="flex items-center justify-between">
              <div className="flex items-center">
                <input
                  type="checkbox"
                  id="remember"
                  className={`h-4 w-4 ${config.accent === 'violet' ? 'text-violet-600 focus:ring-violet-500' : 'text-teal-600 focus:ring-teal-500'} border-stone-300 rounded`}
                />
                <label htmlFor="remember" className="ml-2 block text-sm text-stone-700">
                  Remember me
                </label>
              </div>
              <a href="#" className={`text-sm ${accent.link}`}>
                Forgot password?
              </a>
            </div>

            <button
              type="submit"
              data-testid="login-submit"
              disabled={loading}
              className={`w-full ${accent.button} text-white py-2.5 px-4 rounded-md text-sm font-medium focus:outline-none focus:ring-2 focus:ring-offset-2 disabled:opacity-50 disabled:cursor-not-allowed transition-colors`}
            >
              {loading ? 'Signing in...' : 'Sign In'}
            </button>
          </form>

          {config.showSignup && (
            <p className="mt-4 text-center text-sm text-stone-600">
              Don't have an account?{' '}
              <Link to="/patient/register" className={`${accent.link} font-medium`}>
                Sign up here
              </Link>
            </p>
          )}
        </div>
      </div>
    </div>
  );
}

export default PublicHome;
