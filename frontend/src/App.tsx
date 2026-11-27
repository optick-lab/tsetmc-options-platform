import { BrowserRouter, Route, Routes } from 'react-router-dom';
import { Layout } from './components/Layout';
import { UnderlyingAssetsPage } from './pages/UnderlyingAssetsPage';
import { UnderlyingOptionsPage } from './pages/UnderlyingOptionsPage';
import { RawTradesPage } from './pages/RawTradesPage';

export function App() {
  return (
    <BrowserRouter>
      <Layout>
        <Routes>
          <Route path="/" element={<UnderlyingAssetsPage />} />
          <Route path="/underlyings" element={<UnderlyingAssetsPage />} />
          <Route path="/underlyings/:id/options" element={<UnderlyingOptionsPage />} />
          <Route path="/trades" element={<RawTradesPage />} />
        </Routes>
      </Layout>
    </BrowserRouter>
  );
}

export default App;
