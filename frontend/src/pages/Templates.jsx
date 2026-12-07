import { useState } from 'react'
import { BookMarked } from 'lucide-react'
import PmoPicker, { usePmoPick } from '../components/PmoPicker'
import { DocumentsPanel, GeneratePanel, TemplatesPanel, useMeta } from '../components/panels'
import { Card, Empty, Grid, Modal, Page } from '../components/ui'

function TokenGuide({ open, onClose }) {
  const meta = useMeta()
  return (
    <Modal open={open} onClose={onClose} wide title="Template authoring guide">
      <div className="grid g2" style={{ marginBottom: 16 }}>
        <Card title="Option 1: no changes (PowerPoint)">
          <div className="small" style={{ lineHeight: 1.6 }}>Upload your real deck as-is. The engine detects what each slide is for (title, executive summary, RAID, milestones, financials…) and clones that slide for every section, keeping your masters, fonts, colours, logos and footers. Long tables continue on extra copies marked “(cont.)”. Fix any detection in the <b>Slides & roles</b> tab.</div>
        </Card>
        <Card title="Option 2: tokens (any format)">
          <div className="small" style={{ lineHeight: 1.6 }}>Type tokens straight into text boxes, table cells, Word paragraphs, Excel cells or PDF form fields: <span className="code">{'{{project.name}}'}</span>, <span className="code">{'{{project.end_date|date:%d %b %Y}}'}</span>, <span className="code">{'{{kpi.budget|currency}}'}</span>.
            A table row containing <span className="code">{'{{risks[].title}}'}</span> repeats per risk. Name a chart shape <span className="code">chart:budget</span> or a picture <span className="code">image:org_logo</span> to have them replaced. Speaker notes accept <span className="code">repeat: projects as p</span> and <span className="code">if: risks</span>.</div>
        </Card>
      </div>
      {meta ? Object.entries(meta.tokens).map(([group, toks]) => (
        <div key={group} style={{ marginBottom: 14 }}>
          <h4 style={{ marginBottom: 6 }}>{group}</h4>
          <table className="tbl"><tbody>{toks.map(([k, desc]) => <tr key={k}><td style={{ width: 300 }}><span className="code">{k.startsWith('chart:') || k.startsWith('image:') ? k : `{{${k}}}`}</span></td><td className="small">{desc}</td></tr>)}</tbody></table>
        </div>
      )) : null}
      <div className="small muted">Filters: date, currency, pct, num, upper, lower, title, rag, join, default:text</div>
    </Modal>
  )
}

export default function Templates() {
  const pick = usePmoPick('template.view', 'tpl')
  const [guide, setGuide] = useState(false)
  const [k, setK] = useState(0)
  return (
    <Page title="Template studio" subtitle="Each PMO keeps its own PowerPoint, Word, Excel and PDF templates. Sub-PMOs inherit unless they upload their own."
      actions={<><PmoPicker pick={pick} /><button className="btn" onClick={() => setGuide(true)}><BookMarked size={15} />Authoring guide</button></>}>
      {!pick.id ? <Empty title="You don't have template access on any PMO" /> : (
        <div className="col" style={{ gap: 16 }}>
          <TemplatesPanel key={pick.id} pmoId={pick.id} />
          <Grid cols={2}><GeneratePanel key={'g' + pick.id} pmoId={pick.id} onGenerated={() => setK((x) => x + 1)} /><DocumentsPanel pmoId={pick.id} refreshKey={k} /></Grid>
        </div>
      )}
      <TokenGuide open={guide} onClose={() => setGuide(false)} />
    </Page>
  )
}
