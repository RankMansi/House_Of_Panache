import { AnimatePresence, motion } from "framer-motion";
import { Route, Routes, useLocation } from "react-router-dom";
import Landing from "./landing/Landing";
import Studio from "./studio/Studio";

export default function App() {
  const location = useLocation();
  return (
    <div className="grain min-h-screen" style={{ perspective: 2400 }}>
      <AnimatePresence mode="wait" initial={false}>
        <motion.div
          key={location.pathname}
          style={{ transformOrigin: "left center" }}
          initial={{ rotateY: location.pathname === "/studio" ? 70 : -20, opacity: 0 }}
          animate={{ rotateY: 0, opacity: 1, transition: { duration: 0.6, ease: [0.2, 0.7, 0.2, 1] } }}
          exit={{ rotateY: -95, opacity: 0.2, transition: { duration: 0.55, ease: [0.5, 0, 0.75, 0] } }}
        >
          <Routes location={location}>
            <Route path="/" element={<Landing />} />
            <Route path="/studio" element={<Studio />} />
            <Route path="*" element={<Landing />} />
          </Routes>
        </motion.div>
      </AnimatePresence>
    </div>
  );
}
