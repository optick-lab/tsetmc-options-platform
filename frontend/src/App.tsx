import { BrowserRouter, Route, Routes } from 'react-router-dom';
import { Layout } from './components/Layout';
import { UnderlyingAssetsPage } from './pages/UnderlyingAssetsPage';
import { UnderlyingOptionsPage } from './pages/UnderlyingOptionsPage';
import { RawTradesPage } from './pages/RawTradesPage';
import { QualityDashboardPage } from './pages/QualityDashboardPage';
import { InstrumentDetailPage } from './pages/InstrumentDetailPage';

export function App() {
  return (
    <BrowserRouter>
      <Layout>
        <Routes>
          <Route path="/" element={<UnderlyingAssetsPage />} />
          <Route path="/underlyings" element={<UnderlyingAssetsPage />} />
          <Route path="/underlyings/:id/options" element={<UnderlyingOptionsPage />} />
          <Route path="/trades" element={<RawTradesPage />} />
          <Route path="/quality" element={<QualityDashboardPage />} />
          <Route path="/instruments/:insCode" element={<InstrumentDetailPage />} />
        </Routes>
      </Layout>
    </BrowserRouter>
  );
}

export default App;
