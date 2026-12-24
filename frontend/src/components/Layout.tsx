import { ReactNode } from 'react';
import { NavLink } from 'react-router-dom';
import './Layout.css';

interface LayoutProps {
  children: ReactNode;
}

export function Layout({ children }: LayoutProps) {
  return (
    <div className="app-shell" dir="rtl">
      <header className="app-header">
        <div className="header-container">
          <div className="brand">
            <span className="brand-dot" />
            <span className="brand-name">اپتیک</span>
            <span className="brand-sep">بازار اختیار تهران</span>
          </div>

          <nav className="header-nav">
            <NavLink
              to="/"
              end
              className={({ isActive }) => `nav-pill ${isActive ? 'active' : ''}`}
            >
              بازار
            </NavLink>
            <NavLink
              to="/trades"
              className={({ isActive }) => `nav-pill ${isActive ? 'active' : ''}`}
            >
              ریزمعاملات
            </NavLink>
            <NavLink
              to="/quality"
              className={({ isActive }) => `nav-pill ${isActive ? 'active' : ''}`}
            >
              گزارش کیفیت
            </NavLink>
            <NavLink
              to="/research"
              className={({ isActive }) => `nav-pill ${isActive ? 'active' : ''}`}
            >
              نوسان ضمنی (IV)
            </NavLink>
          </nav>

          <div className="source-chip" title="cdn.tsetmc.com">
            <span className="source-live" />
            منبع: TSETMC
          </div>
        </div>
      </header>

      <main className="page-sheet">
        <div className="sheet-container">{children}</div>
      </main>
    </div>
  );
}

export default Layout;
