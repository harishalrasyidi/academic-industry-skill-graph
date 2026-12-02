import { BrowserRouter as Router, Routes, Route } from 'react-router-dom';
import Navbar from './components/Navbar';
import Home from './pages/Home';
import EntityExplorer from './pages/EntityExplorer';
import QueryService from './pages/QueryService';
import CQCatalog from './pages/CQCatalog';
import PropertyExplorer from './pages/PropertyExplorer';
import './index.css';

function App() {
  return (
    <Router>
      <div className="app-container">
        <Navbar />
        <main className="main-content">
          <Routes>
            <Route path="/" element={<Home />} />
            <Route path="/entity/:id" element={<EntityExplorer />} />
            <Route path="/property/:id" element={<PropertyExplorer />} />
            <Route path="/query" element={<QueryService key="sparql" defaultMode="sparql" />} />
            <Route path="/ask" element={<QueryService key="nl" defaultMode="nl" />} />
            <Route path="/cq" element={<CQCatalog />} />
          </Routes>
        </main>
      </div>
    </Router>
  );
}

export default App;
