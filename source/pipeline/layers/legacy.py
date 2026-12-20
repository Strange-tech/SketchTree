"""Create English viewer pages without modifying the archived baseline HTML."""
from pathlib import Path
import json
import re
import sys

# All archived stroke arrays and model data stay byte-for-byte intact. The
# shell and visible status labels in these stand-alone pages are localized.
NATIVE = {
    "树影 · 原生 Codex 逐笔速写": "Native Codex · Stroke replay",
    "树影": "Tree study",
    "钢笔画与参考照片": "Pen sketch and reference photograph",
    "横向伸展的树冠，分叉的树干与交叉排线组成的黑白速写": "Crosshatched ink drawing of a tree with a forked trunk and a spreading crown",
    "用户提供的乔木照片": "Reference photograph of the tree",
    "查看原图": "Show photo",
    "返回速写": "Show sketch",
    "完成": "Complete",
    "绘制笔数": "Stroke count",
    "上一笔": "Previous",
    "播放过程": "Replay",
    "下一笔": "Next",
    "跳至阶段": "Go to stage",
    "播放速度": "Speed",
    "逐笔慢放": "Slow motion",
    "单笔放大": "Stroke detail",
    "当前笔画的笔锋和墨色": "Shape and tone of the current stroke",
    "暂停或逐笔慢放，查看落笔细节": "Pause or slow down to inspect the stroke.",
    "从头绘制": "Start over",
    "查看完成稿": "Show final sketch",
    "空格": "Space",
    "播放或暂停": "Play or pause",
    "逐笔查看": "Step through",
    "树干与树皮": "Trunk and bark",
    "主枝": "Main branches",
    "细枝": "Twigs",
    "树冠轮廓": "Crown outline",
    "叶簇": "Leaf clusters",
    "交叉排线": "Crosshatching",
    "暗部与叶尖": "Shadows and tips",
    "暂停": "Pause",
    "开始绘制": "Play",
    "继续播放": "Resume",
    "笔": "strokes",
    "<aside>": '<aside><a class="legacyBack" href="../../index.html#compare">← Compare methods</a>',
    "</style>": """
    .legacyBack{display:inline-block;text-decoration:none;font-size:13px;color:#14523f;margin-bottom:12px}
    .legacyBack:hover{text-decoration:underline}
    h1{font-family:Georgia,serif;font-size:30px;letter-spacing:-.02em}
    .ed{letter-spacing:.07em}
    .row button{padding-inline:8px}
    .mid{grid-template-columns:minmax(0,1fr) minmax(0,1fr)}
    .fl.between,.foot{flex-wrap:wrap}
    .foot{justify-content:space-between;font-size:12px}
    @media(max-width:440px){.row button,.mid select,.foot{font-size:12px}.foot{gap:6px}.detail{padding-inline:8px}.ed{font-size:10px}header button{padding-inline:8px}h1{font-size:24px}}
    </style>""",
}

V12 = {
    "SKETCHTREE　/　第十二版": "SKETCHTREE / V12",
    "邻近笔序": "CLUSTER ORDER",
    "最大笔数": "Stroke limit",
    "选择笔数上限": "Choose stroke limit",
    "无上限": "Unlimited",
    "读取笔迹…": "Reading strokes…",
    "三维模型": "3D model",
    "拖动旋转": "Drag to rotate",
    "对齐画纸": "Align views",
    "三维树木，拖动旋转，点击选择枝干或叶团": "3D tree. Drag to rotate or click to select a branch or cluster.",
    "载入三维模型…": "Loading 3D model…",
    "完整网格": "Full mesh",
    "素描成稿": "Final sketch",
    "看叶片": "Leaves",
    "显示叶团在画纸上的访问顺序": "Show the order in which clusters are drawn",
    "笔序路线": "Path",
    "黑白": "Ink",
    "按簇分色": "Color",
    "叶团素描，点击笔迹反查部件，拖动平移": "Tree sketch. Click a stroke to select its 3D part, or drag to pan.",
    "载入叶团笔迹…": "Loading clusters…",
    "点击笔迹选簇": "Click a stroke to select its cluster",
    "整树": "Tree",
    "放大树皮与分枝交接处": "Zoom in on bark and branch junctions",
    "查看树干": "Trunk",
    "树冠": "Crown",
    "放大本簇": "Zoom in",
    "独看一簇": "Isolate",
    "上一簇": "Previous",
    "选择叶团　·　共 '+groups.length+' 簇": "Select cluster",
    "选择叶团": "Select cluster",
    "下一簇": "Next",
    "取消选择": "Clear",
    "从头回放": "Replay",
    "只播首簇": "First cluster",
    "查看树冠刻画前的完整枝架": "Show the entire branch structure before adding foliage",
    "枝干": "Branches",
    "仅查看枝干与分散在各簇中的铺调笔迹": "Show the branches and shading strokes only",
    "明暗层": "Shading",
    "从第一簇开始，按画纸上的邻近顺序回放": "Start with the first cluster and work through adjacent clusters",
    "逐簇回放": "Clusters",
    "成稿": "Final",
    "播放速度": "Playback speed",
    "逐笔进度": "Stroke progress",
    "点选模型或画纸上的叶团。滚轮缩放，拖动画纸可同步平移两侧。": "Click a cluster in either view. Scroll to zoom, or drag the sketch to pan both views.",
    "需要支持 WebGL 2 的浏览器和显卡": "The 3D model requires WebGL 2.",
    "浏览器不支持 gzip 解压": "This browser cannot decompress gzip data.",
    "需要 GLB 2.0 格式的树木模型": "The tree model must use GLB 2.0.",
    "无法初始化三维视图缓冲区": "Could not initialize the 3D view.",
    "树皮纵脊": "Bark ridges",
    "树皮裂隙": "Bark fissures",
    "分枝枝领": "Branch collar",
    "断续轮廓": "Broken contour",
    "枝干背光面": "Branch shadow",
    "枝干走向": "Branch axis",
    "枯笔轮廓": "Dry edge",
    "近枝边缘": "Near edge",
    "树皮刻痕": "Bark marks",
    "鳞状树皮": "Bark scales",
    "木纹": "Wood grain",
    "枝干轮廓": "Branch outline",
    "根部起伏": "Root flare",
    "树皮": "Bark",
    "枝梢": "Twig",
    "已旋转": "Rotation",
    "俯仰": "Pitch",
    "正交对齐": "Aligned view",
    "主干": "Trunk",
    "连续枝干": "Branch structure",
    "完整枝干": "All branches",
    "枝干起形": "Branch outline",
    "仅显示枝干与铺调笔迹": "Branches and shading",
    "全树明暗": "Tree shading",
    "静态分层查看": "Layer preview",
    "步": "steps",
    "树冠边缘": "Crown edge",
    "叶团排线": "Cluster hatching",
    "叶尖": "Leaf tips",
    "叶团转折": "Cluster fold",
    "转折排线": "Contour hatching",
    "提笔移位": "Pen lift",
    "局部擦除　·　遮挡枝线": "Erasing hidden branches",
    "本簇明暗": "Cluster shading",
    "刻画叶团": "Cluster detail",
    "树中可见部分": "Visible strokes",
    "回到树中": "Back to tree",
    "整树模型": "Full tree",
    "独立叶团投影": "Isolated cluster",
    "个叶团": "clusters",
    "本簇笔迹": "Cluster strokes",
    "单叶核对": "Leaf detail",
    "单簇起形": "Cluster outline",
    "邻近逐簇": "Cluster replay",
    "看起形": "Outline",
    "含原先被遮挡的部分": "Includes hidden leaves",
    "本档所选笔迹": "Strokes within the selected limit",
    "绿线为笔序，橙色为当前簇": "Green path · Orange active cluster",
    "绿线为笔序，橙色为终点": "Green path · Orange endpoint",
    "同一簇内铺调与细节连续绘制": "Shading and detail follow each other in each cluster",
    "同簇同色 · 点选查看编号": "Click a color to see the cluster ID",
    "点击笔迹选择枝干或叶团": "Click a stroke to select a branch or cluster",
    "叶团": "Cluster",
    "全树完成": "Complete",
    "片叶": "leaves",
    "簇": "clusters",
    "次擦除": "erasures",
    "查看这一簇的完整结构。点「回到树中」查看它在整树中的受光和遮挡。": "The entire cluster is visible here. Select Back to tree to see its lighting and occlusion.",
    "只播放当前上限所选的本簇笔迹。点「回到树中」恢复整树。": "Only strokes within the selected limit appear. Choose Back to tree to restore the full view.",
    "点选枝干，核对素描与模型上的分叉。点「枝干」看枝架，点「成稿」看最终结果。": "Click a branch to match it to the model. Choose Branches for the structure or Final for the full sketch.",
    "「明暗层」单独显示整体调子。点「逐簇回放」观察每个叶团如何就近铺调并刻画细节。": "Shading shows the overall tones. Select Clusters to replay the shading and detail of neighboring clusters.",
    "点「只播枝干」查看轮廓、分叉与树皮。点「逐簇回放」从第一个叶团开始。": "Use Wood only to replay outlines, forks and bark. Choose Clusters to start with the first cluster.",
    "绿线连接正面投影下各叶团的位置。路线仅供查看，不计入笔迹。拖动画纸平移，滚轮同步放大。": "The green guide connects projected cluster positions. It does not count as ink. Drag to pan and scroll to zoom.",
    "实心点表示正在落笔，空心点表示提笔移位。每簇画完再移向下一簇。按空格暂停。": "A solid dot marks a stroke. A hollow dot marks a pen lift. Each cluster is completed in one visit. Press Space to pause.",
    "点「逐簇回放」从第一簇开始。点「笔序路线」查看叶团顺序。点击任一侧的枝干或叶团，可核对同一部件。": "Select Clusters to replay the crown or Path to see the route. Select a branch or cluster in either view to locate it in both.",
    "暂停": "Pause",
    "播放": "Play",
    "重画本簇": "Redraw",
    "只播枝干": "Wood only",
    "只播本簇": "This cluster",
    "橙色为本簇明暗笔迹": "Orange marks this cluster’s shading",
    "橙色为选中的枝干": "Orange marks the selected branch",
    "此簇只参与整体明暗，未分配局部细节笔触。": "This cluster contributes shading but has no separate detail strokes.",
    "点「枝干」看连续结构，点「成稿」恢复整树。": "Choose Branches to view the structure or Final to restore the whole tree.",
    "该叶团未分配独立笔迹。选取其他叶团，或切换到更高的笔数上限。": "This cluster has no strokes. Select another cluster or increase the stroke limit.",
    "这一枝未分配单独的笔迹。请选择已绘出的枝条。": "This branch has no strokes. Select a branch that appears in the drawing.",
    "当前文件没有附上完整独立投影。": "The full cluster view is unavailable.",
    "载入笔迹…": "Loading strokes…",
    "实际 ": "Total ",
    "共 ": "",
    "进度包含绘制和擦除，笔数仅统计绘制。": "Progress includes drawing and erasing. Only drawing counts toward the stroke limit.",
    "当前笔数与总笔数": "Current and total stroke count",
    "载入绘画数据失败。请用支持 gzip 解压的新版浏览器打开。": "Unable to load strokes. Use a browser that supports gzip decompression.",
    "数据异常": "Load error",
    "三维模型需要 WebGL 2。仍可在右侧画纸浏览和回放。": "The model requires WebGL 2. The sketch and replay are still available.",
    "笔": "strokes",
    "　": " ",
    'href="../../index.html#budgets">← 返回笔数实验': 'id="versionBack" href="../../compare-12.5.html">← Compare versions',
    'activeBudget=key;': """activeBudget=key;
  $('versionBack').href='../../compare-12.5.html?'+new URLSearchParams({tree:'__TREE_ID__',budget:key});""",
    "</style>": """
    h1{font-family:Georgia,serif;letter-spacing:0}
    h2{letter-spacing:0}
    small{letter-spacing:.1em}
    .top,.top .pair,.bar,.transport,.transport .row{flex-wrap:wrap}
    .bar{gap:3px 9px}
    .transport #seek{flex:1;min-width:125px}
    .transport button{padding-inline:8px}
    #which{min-width:150px}
    #budgetBox{display:grid;grid-template-columns:repeat(4,auto)}
    #budgetBox button{padding-inline:10px}
    @media(max-width:1030px){.viewLabel{display:none}#budgetBox button{font-size:12px;padding-inline:6px}}
    @media(max-width:790px){.viewLabel{display:inline}.top .pair{gap:4px}}
    @media(max-width:600px){#budgetBox button{font-size:11px;padding-inline:3px}.viewLabel{display:none}}
    @media(max-width:520px){
      .transport .row{grid-template-columns:repeat(6,minmax(0,1fr));gap:4px}
      .transport .row button,.transport .row select{min-width:0!important;grid-column:span 2;grid-row:auto;font-size:11px}
      .transport .row #speed{grid-column:span 6}
      .group{display:grid;grid-template-columns:auto minmax(0,1fr) auto auto}
      #which{min-width:0;width:100%}
      #budgetBox{grid-template-columns:repeat(4,minmax(0,auto))}
      .top .pair{flex-wrap:wrap}
    }
    @media(max-width:365px){
      #budgetBox button{font-size:10px;padding-inline:2px}
      header nav a{font-size:11px;padding-inline:5px}
      .toolbar button{font-size:11px}
    }
    </style>""",
}

def localize(source, destination, table, tree=''):
    mapping = {'lang="zh-CN"': 'lang="en"', "'zh-CN'": "'en-US'", **table}
    lookup = re.compile('|'.join(re.escape(k) for k in sorted(mapping, key=len, reverse=True)))
    destination.parent.mkdir(exist_ok=True, parents=True)
    target = destination.with_suffix('.tmp.html')
    with source.open('rb') as src, target.open('wb') as dst:
        for raw in src:
            # The packed GLB and stroke records are large ASCII-only script tags.
            if len(raw) > 16384 and raw.isascii():
                dst.write(raw)
                continue
            line = lookup.sub(lambda m:mapping[m[0]],raw.decode('utf8')).replace('__TREE_ID__',tree)
            if re.search('[一-鿿]',line):
                raise ValueError(f'Untranslated viewer label in {source}: {line[:170]}')
            dst.write(line.encode('utf8'))
    target.replace(destination)


def build(root):
    src = root/'results-v12'
    out = root/'results-v12.5'
    localize(root/'references/Tree-01/Tree-studio.html', out/'tree/native.html', NATIVE)
    items = json.loads((src/'manifest.json').read_bytes())['items']
    for item in items:
        key = item['id']
        if not re.fullmatch(r'[A-Za-z0-9_-]+', key):
            raise ValueError(f'Unexpected sample name {key}')
        localize(src/key/'replay.html', out/key/'replay-v12.html', V12, key)
    print(f'English viewers: {len(items)} archived trees and the native Codex study')


if __name__ == '__main__':
    build(Path(sys.argv[1]).resolve() if len(sys.argv)>1 else Path(__file__).resolve().parents[2])
