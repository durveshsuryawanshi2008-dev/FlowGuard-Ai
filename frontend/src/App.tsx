import React, { Suspense, lazy } from 'react';
import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom';
import { Layout } from './components/Layout';
import { LoadingSpinner } from './components/EmptyState';

// Route-level lazy loading for faster initial paint & smaller bundles
const OverviewPage = lazy(() =>
  import('./pages/OverviewPage').then((m) => ({ default: m.OverviewPage }))
);
const Account360Page = lazy(() =>
  import('./pages/Account360Page').then((m) => ({ default: m.Account360Page }))
);
const SuspiciousAccountsPage = lazy(() =>
  import('./pages/SuspiciousAccountsPage').then((m) => ({ default: m.SuspiciousAccountsPage }))
);
const InvestigationsPage = lazy(() =>
  import('./pages/InvestigationsPage').then((m) => ({ default: m.InvestigationsPage }))
);
const ScenarioLabPage = lazy(() =>
  import('./pages/ScenarioLabPage').then((m) => ({ default: m.ScenarioLabPage }))
);
const TransactionsPage = lazy(() =>
  import('./pages/TransactionsPage').then((m) => ({ default: m.TransactionsPage }))
);
const NetworkPage = lazy(() =>
  import('./pages/NetworkPage').then((m) => ({ default: m.NetworkPage }))
);
const DetectionPage = lazy(() =>
  import('./pages/DetectionPage').then((m) => ({ default: m.DetectionPage }))
);
const AnalyticsPage = lazy(() =>
  import('./pages/AnalyticsPage').then((m) => ({ default: m.AnalyticsPage }))
);
const ReportsPage = lazy(() =>
  import('./pages/ReportsPage').then((m) => ({ default: m.ReportsPage }))
);
const DataManagementPage = lazy(() =>
  import('./pages/DataManagementPage').then((m) => ({ default: m.DataManagementPage }))
);

export const App: React.FC = () => (
  <BrowserRouter>
    <Layout>
      <Suspense fallback={<LoadingSpinner label="Loading view..." />}>
        <Routes>
          <Route path="/" element={<OverviewPage />} />
          <Route path="/accounts" element={<Account360Page />} />
          <Route path="/accounts/:accountId" element={<Account360Page />} />
          <Route path="/suspicious" element={<SuspiciousAccountsPage />} />
          <Route path="/investigations" element={<InvestigationsPage />} />
          <Route path="/scenarios" element={<ScenarioLabPage />} />
          <Route path="/transactions" element={<TransactionsPage />} />
          <Route path="/network" element={<NetworkPage />} />
          <Route path="/detection" element={<DetectionPage />} />
          <Route path="/analytics" element={<AnalyticsPage />} />
          <Route path="/reports" element={<ReportsPage />} />
          <Route path="/data" element={<DataManagementPage />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </Suspense>
    </Layout>
  </BrowserRouter>
);

export default App;
