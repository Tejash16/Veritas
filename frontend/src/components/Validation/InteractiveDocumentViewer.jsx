import React from 'react';

import Card from '../ui/Card';
import PageControls from './PageControls';

const InteractiveDocumentViewer = ({
  validationData, currentPage, setCurrentPage,
  showBoundingBoxes,
  canvasRef, overlayCanvasRef, onCanvasClick, onCanvasMouseMove
}) => {
  const totalPages = validationData?.document_preview?.total_pages || 0;

  return (
    <Card padded={false} className="overflow-hidden flex flex-col h-[570px]">
      <div className="px-6 py-5 border-b border-gray-200 flex items-center justify-between flex-shrink-0">
        <div>
          <h3 className="text-sm font-semibold text-gray-900 uppercase tracking-wide mb-1">Document Preview</h3>
          <p className="text-xs text-gray-500">Click highlighted values to inspect</p>
        </div>
        <div className="px-3 py-1.5 bg-brand-100 rounded-md text-xs font-semibold text-brand-700">
          Page {currentPage + 1} / {totalPages}
        </div>
      </div>

      <div className="relative bg-gray-100 overflow-auto p-4 flex-1">
        <div className="relative">
          <canvas
            ref={canvasRef}
            className="block"
            style={{ maxWidth: '100%', height: 'auto' }}
          />
          <canvas
            ref={overlayCanvasRef}
            onClick={onCanvasClick}
            onMouseMove={onCanvasMouseMove}
            className="absolute top-0 left-0 cursor-pointer"
            style={{
              maxWidth: '100%',
              height: 'auto',
              pointerEvents: showBoundingBoxes ? 'auto' : 'none'
            }}
          />
        </div>
      </div>

      <div className="px-6 py-4 border-t border-gray-200 bg-white flex-shrink-0">
        <PageControls page={currentPage} totalPages={totalPages} onChange={setCurrentPage} />
      </div>
    </Card>
  );
};

export default InteractiveDocumentViewer;
