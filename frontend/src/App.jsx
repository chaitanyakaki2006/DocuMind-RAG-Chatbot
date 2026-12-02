import { Routes, Route } from 'react-router-dom';
import { lazy, Suspense } from 'react';
import ErrorBoundary from './components/common/ErrorBoundary.jsx';
import { DefaultErrorFallback } from './components/common/DefaultErrorFallback.jsx';

const Home = lazy(() => import('./pages/Home.jsx'));
const Chat = lazy(() => import('./pages/Chat.jsx'));

const handleAppError = (error, errorInfo) => {
  console.error('App-level error:', error, errorInfo);
};

function App() {
  return (
    <ErrorBoundary
      fallback={<DefaultErrorFallback />}
      onError={handleAppError}
    >
      <Suspense>
        <Routes>
          <Route path="/" element={<Home />} />
          <Route path="/chat/:conversationId?" element={<Chat />} />
        </Routes>
      </Suspense>
    </ErrorBoundary>
  );
}

export default App;
