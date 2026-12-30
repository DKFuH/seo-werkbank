import { lazy, Suspense } from "react";
import { Navigate, Route, Routes } from "react-router-dom";
import Layout from "./components/Layout";
import { Spinner } from "./components/ui";
import { SiteProvider, useAuth } from "./lib/context";
import Login from "./pages/Login";

const Dashboard = lazy(() => import("./pages/Dashboard"));
const PriorityCenter = lazy(() => import("./pages/PriorityCenter"));
const Sites = lazy(() => import("./pages/Sites"));
const Audit = lazy(() => import("./pages/Audit"));
const IssueDetail = lazy(() => import("./pages/IssueDetail"));
const PageDetail = lazy(() => import("./pages/PageDetail"));
const Crawler = lazy(() => import("./pages/Crawler"));
const Logs = lazy(() => import("./pages/Logs"));
const Redirects = lazy(() => import("./pages/Redirects"));
const Diagnostics = lazy(() => import("./pages/Diagnostics"));
const InternalLinks = lazy(() => import("./pages/InternalLinks"));
const Sitemaps = lazy(() => import("./pages/Sitemaps"));
const Schema = lazy(() => import("./pages/Schema"));
const PageSpeed = lazy(() => import("./pages/PageSpeed"));
const International = lazy(() => import("./pages/International"));
const Local = lazy(() => import("./pages/Local"));
const Keywords = lazy(() => import("./pages/Keywords"));
const Serp = lazy(() => import("./pages/Serp"));
const Content = lazy(() => import("./pages/Content"));
const ContentRefresh = lazy(() => import("./pages/ContentRefresh"));
const UrlPortfolio = lazy(() => import("./pages/UrlPortfolio"));
const ContentGap = lazy(() => import("./pages/ContentGap"));
const ContentIntelligence = lazy(() => import("./pages/ContentIntelligence"));
const OpportunityValue = lazy(() => import("./pages/OpportunityValue"));
const SeoWork = lazy(() => import("./pages/SeoWork"));
const AiVisibility = lazy(() => import("./pages/AiVisibility"));
const CompetitorRadar = lazy(() => import("./pages/CompetitorRadar"));
const SeoEvidence = lazy(() => import("./pages/SeoEvidence"));
const ContentProposals = lazy(() => import("./pages/ContentProposals"));
const RankTracking = lazy(() => import("./pages/RankTracking"));
const RankKeyword = lazy(() => import("./pages/RankKeyword"));
const ResearchWorkspace = lazy(() => import("./pages/ResearchWorkspace"));
const ResearchQuality = lazy(() => import("./pages/ResearchQuality"));
const ResearchMonitoring = lazy(() => import("./pages/ResearchMonitoring"));
const ConversionTrust = lazy(() => import("./pages/ConversionTrust"));
const AiIntelligence = lazy(() => import("./pages/AiIntelligence"));
const AiResults = lazy(() => import("./pages/AiResults"));
const ProjectAssistant = lazy(() => import("./pages/ProjectAssistant"));
const ContentStudio = lazy(() => import("./pages/ContentStudio"));
const WdfIdf = lazy(() => import("./pages/WdfIdf"));
const Geo = lazy(() => import("./pages/Geo"));
const Matomo = lazy(() => import("./pages/Matomo"));
const ExternalAnalytics = lazy(() => import("./pages/ExternalAnalytics"));
const Competitors = lazy(() => import("./pages/Competitors"));
const Backlinks = lazy(() => import("./pages/Backlinks"));
const SearchConsole = lazy(() => import("./pages/SearchConsole"));
const SearchPerformance = lazy(() => import("./pages/SearchPerformance"));
const Bing = lazy(() => import("./pages/Bing"));
const Monitoring = lazy(() => import("./pages/Monitoring"));
const Health = lazy(() => import("./pages/Health"));
const Reports = lazy(() => import("./pages/Reports"));
const Settings = lazy(() => import("./pages/Settings"));
const Help = lazy(() => import("./pages/Help"));
const Maintenance = lazy(() => import("./pages/Maintenance"));

export default function App() {
  const { user, loading } = useAuth();
  if (loading) return <Spinner label="Wird gestartet…" />;
  if (!user) return <Login />;
  return (
    <SiteProvider>
      <Layout>
        <Suspense fallback={<Spinner />}>
          <Routes>
            <Route path="/" element={<Dashboard />} />
            <Route path="/priorities" element={<PriorityCenter />} />
            <Route path="/sites" element={<Sites />} />
            <Route path="/audit" element={<Audit />} />
            <Route path="/audit/issues/:ruleId" element={<IssueDetail />} />
            <Route path="/pages/:crawlId/:pageId" element={<PageDetail />} />
            <Route path="/crawler" element={<Crawler />} />
            <Route path="/redirects" element={<Redirects />} />
            <Route path="/logs" element={<Logs />} />
            <Route path="/diagnostics" element={<Diagnostics />} />
            <Route path="/internal-links" element={<InternalLinks />} />
            <Route path="/sitemaps" element={<Sitemaps />} />
            <Route path="/schema" element={<Schema />} />
            <Route path="/pagespeed" element={<PageSpeed />} />
            <Route path="/international" element={<International />} />
            <Route path="/local" element={<Local />} />
            <Route path="/keywords" element={<Keywords />} />
            <Route path="/serp" element={<Serp />} />
            <Route path="/content" element={<Content />} />
            <Route path="/content-refresh" element={<ContentRefresh />} />
            <Route path="/url-portfolio" element={<UrlPortfolio />} />
            <Route path="/content-gap" element={<ContentGap />} />
            <Route path="/content-intelligence" element={<ContentIntelligence />} />
            <Route path="/opportunity-value" element={<OpportunityValue />} />
            <Route path="/seo-work" element={<SeoWork />} />
            <Route path="/ai-visibility" element={<AiVisibility />} />
            <Route path="/competitor-radar" element={<CompetitorRadar />} />
            <Route path="/seo-evidence" element={<SeoEvidence />} />
            <Route path="/content-proposals" element={<ContentProposals />} />
            <Route path="/rank-tracking" element={<RankTracking />} />
            <Route path="/rank-tracking/keywords/:id" element={<RankKeyword />} />
            <Route path="/research" element={<ResearchWorkspace />} />
            <Route path="/research-quality" element={<ResearchQuality />} />
            <Route path="/research-monitoring" element={<ResearchMonitoring />} />
            <Route path="/conversion-trust" element={<ConversionTrust />} />
            <Route path="/ai-intelligence" element={<AiIntelligence />} />
            <Route path="/ai-results" element={<AiResults />} />
            <Route path="/project-assistant" element={<ProjectAssistant />} />
            <Route path="/content-studio" element={<ContentStudio />} />
            <Route path="/wdf-idf" element={<WdfIdf />} />
            <Route path="/geo" element={<Geo />} />
            <Route path="/matomo" element={<Matomo />} />
            <Route path="/external-analytics" element={<ExternalAnalytics />} />
            <Route path="/competitors" element={<Competitors />} />
            <Route path="/backlinks" element={<Backlinks />} />
            <Route path="/search-console" element={<SearchConsole />} />
            <Route path="/search-performance" element={<SearchPerformance />} />
            <Route path="/bing" element={<Bing />} />
            <Route path="/monitoring" element={<Monitoring />} />
            <Route path="/health" element={<Health />} />
            <Route path="/reports" element={<Reports />} />
            <Route path="/settings" element={<Settings />} />
            <Route path="/maintenance" element={<Maintenance />} />
            <Route path="/help" element={<Help />} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </Suspense>
      </Layout>
    </SiteProvider>
  );
}
