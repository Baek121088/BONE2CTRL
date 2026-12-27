# -*- coding: utf-8 -*-
"""Plain English file names for copies of textures with Japanese, Chinese or Korean names.

Works offline. A name is cut into known words (the cut that leaves the least unexplained wins); what no word covers is
spelled out: kana as romaji, Hangul as it sounds, Chinese characters by their reading. So every name gives something
readable and no character is dropped. The files of the user are never renamed: a model finds its textures by their names.
"""
import re
import unicodedata

from . import han_table
from .mmd_studio.engine.naming import _kana_to_romaji

# English, then the words for it. Traditional forms are not needed next to simplified ones (see _plain).
_WORDS = """
FrontHair 前髪 前发 刘海 流海 앞머리
BackHair 後ろ髪 後髪 后发 后头发 後头发 뒷머리
SideHair 横髪 侧发 鬓发 鬓角 もみあげ 옆머리
LongHair 长发 ロングヘア
ShortHair 短发 ショートヘア
Hair 髪の毛 かみのけ かみ ヘアー ヘア 头发 发 毛发 发丝 머리카락 헤어 머릿결
HairShadow 发影 髪影 发阴影 头发阴影
HairHighlight 发高光 天使輪 天使轮 天使の輪 头发高光
HairOrnament 髪飾り 发饰 头饰 头飾 髪留め 发夹 发卡 ヘアピン 머리장식 머리핀
HairRibbon 发带 髪リボン ヘアリボン 发绳
Headband カチューシャ ヘッドバンド 发箍 头箍 头带 머리띠
Twintail ツインテール ツインテ 双马尾 双尾 트윈테일
Ponytail ポニーテール ポニテ 马尾 单马尾 포니테일
Braid 三つ編み みつあみ おさげ 辫子 麻花辫 땋은머리
Bun お団子 おだんご 团子头 丸子头 发髻
Ahoge アホ毛 あほ毛 呆毛
Beard 髭 ひげ ヒゲ 胡子 胡须 수염
Face 顔 かお フェイス 脸 脸部 面部 颜 颜面 颊面 얼굴 페이스
FaceShadow 顔影 脸影 脸阴影 脸部阴影 颜影
Head 头部 头 あたま ヘッド 脑袋 머리
Forehead 額 额 额头 おでこ 이마
Cheek 頬 颊 ほっぺ ほほ 脸颊 뺨 볼
Blush 頬染め 頬赤 照れ てれ 赤面 腮红 脸红 害羞 红晕 チーク 홍조 볼터치
Chin 顎 颚 下巴 あご 턱
Pupil 瞳孔 동공
Iris 虹彩 虹膜 홍채
EyeWhite 白目 しろめ 眼白 白眼 흰자 흰자위
EyeHighlight 目ハイライト 瞳ハイライト 目光 眼高光 眼睛高光 高光眼 瞳高光 눈하이라이트
EyeShadowed 目影 眼影阴影
Eyebrow 眉毛 まゆげ まゆ 眉 眉目 눈썹
Eyelash まつ毛 まつげ マツゲ 睫毛 睫 眼睫毛 속눈썹
Eyelid まぶた 瞼 睑 眼皮 眼睑 눈꺼풀
Eyeshadow アイシャドウ アイシャドー 眼影 아이섀도
Eyeliner アイライン 眼线 아이라인
DoubleEyelid 二重 双眼皮 쌍꺼풀
Eye 眼睛 眼球 目 眼 瞳 ひとみ 眼瞳 双眼 アイ 目玉 瞳仁 눈동자 눈알 눈
Tear 涙 なみだ 泪 眼泪 泪水 눈물
Nose 鼻子 鼻 はなすじ 코
Lipstick 口紅 口红 唇彩 립스틱
Lip 唇 くちびる リップ 嘴唇 입술
Mouth 口内 口腔 口 くち 嘴巴 嘴 口中 입안 입
Teeth 歯 齿 は歯 牙齿 牙 キバ 이빨 치아 이
Tongue 舌头 舌 ベロ べろ 혀
Ear 耳朵 耳 みみ 귀
CatEar 猫耳 ネコミミ ねこみみ 고양이귀
Expression 表情 表情差分 ひょうじょう 표정
Makeup 化粧 メイク 化妆 妆 妆容 화장
Tattoo 刺青 タトゥー 纹身 文身 문신
Scar 傷 伤 伤疤 疤 傷跡 흉터 상처
Sweat 汗 あせ 汗水 땀
Blood 血 血液 血痕 血迹 피
Dirt 汚れ 汚 污 污渍 脏 때
Mole ほくろ 痣 泪痣 점
Skin 素肌 肌色 肌 はだ 皮肤 皮 肤 スキン 肉 피부 살
UpperBody 上半身 上身 상체 상반신
LowerBody 下半身 下身 하체 하반신
Body 身体 体 からだ 躯体 躯干 躯 肢体 本体 全身 胴体 胴 ボディー ボディ 몸체 몸통 몸 바디 신체
Bone 骨 骨头 ボーン 뼈
Neck 首 くび 脖子 颈 脖 颈部 목
Shoulder 肩 かた 肩膀 肩部 어깨
Chest 胸部 胸 むね 乳 가슴
Belly 腹 腹部 おなか お腹 肚子 배
Navel へそ 臍 肚脐 배꼽
Waist 腰 腰部 こし 허리
Back 背中 背 背部 后背 등
Hip 尻 お尻 おしり 屁股 臀 엉덩이
Arm 腕 うで 胳膊 手臂 臂 アーム 팔
Elbow 肘 ひじ 手肘 팔꿈치
Wrist 手首 手腕 손목
Hand 手 手部 ハンド 손
Finger 指 ゆび 手指 손가락
Nail 爪 つめ ネイル 指甲 손톱
Leg 脚 腿 大腿 小腿 レッグ 다리
Knee 膝 ひざ 膝盖 무릎
Ankle 足首 脚踝 발목
Foot 足 あし 脚部 足部 발
Toe つま先 脚趾 足指 발가락
Tail 尻尾 しっぽ シッポ 尾巴 尾 テール 꼬리
Wing 羽根 翼 羽 はね 翅膀 翅 ウイング 羽翼 翎 날개
Feather 羽毛 깃털
Horn 角 つの ツノ 犄角 뿔
Halo 光輪 光环 光圈 ヘイロー ヘイロウ 후광 헤일로
Scale 鱗 鳞 鳞片 うろこ 비늘
Clothes 衣装 衣裳 衣服 洋服 服装 服饰 服飾 服 ふく 衣 衣物 着 옷 의상 의복 복장
InnerClothes 内搭 インナー 里衣 이너
OuterClothes 外衣 外装 外衣服 겉옷
Top 上衣 トップス 상의
Bottom 下装 下衣 ボトムス 하의
Uniform 制服 セーラー服 校服 军服 学生服 ユニフォーム 水手服 교복 제복
Kimono 着物 和服 浴衣 きもの 기모노 유카타
Hakama 袴 はかま
Hanfu 汉服 한푸
Hanbok 韩服 한복
Qipao 旗袍 チャイナドレス チャイナ 치파오
MaidDress 女仆装 メイド服 메이드복
Dress ワンピース ワンピ ドレス 连衣裙 裙子 裙装 礼服 드레스 원피스
Skirt スカート すかーと 裙摆 裙 短裙 长裙 치마 스커트
Petticoat パニエ ペチコート 衬裙 裙撑 속치마
Underwear 下着 したぎ 内衣 内裤 パンティ パンティー ショーツ ぱんつ 胖次 속옷 팬티
Bra ブラジャー ブラ 胸罩 文胸 브라
Swimsuit 水着 みずぎ 泳装 泳衣 比基尼 ビキニ 수영복 비키니
Leotard レオタード 紧身衣 连体衣 레오타드
Bodysuit ボディスーツ スーツ 战斗服 战衣 슈트
Shirt シャツ 衬衫 衬衣 T恤 Tシャツ ブラウス 셔츠 블라우스
Hoodie パーカー 卫衣 帽衫 후드티
Sweater セーター ニット 毛衣 针织 스웨터 니트
Vest ベスト チョッキ 马甲 背心 조끼
Jacket ジャケット 上着 うわぎ 外套 夹克 ブレザー 羽織 자켓 재킷 외투
Coat コート 大衣 风衣 코트
Cape マント ケープ 披风 斗篷 披肩 マントー 망토 케이프
Hood フード 兜帽 帽兜 후드
Sleeve 袖子 袖 そで 袖口 スリーブ 소매
Cuff カフス 袖扣 커프스
Collar 襟 えり 衣领 领子 领 领口 옷깃 칼라
Choker チョーカー 颈带 项圈 首輪 颈环 초커
Pants ズボン パンツ 裤子 裤 长裤 바지 팬츠
Shorts 短パン ショートパンツ 短裤 热裤 반바지
Overalls オーバーオール 背带裤 멜빵바지
Suspenders サスペンダー 背带 吊带 ガーターベルト ガーター 멜빵 가터벨트
Apron エプロン 围裙 앞치마
Armor 鎧 よろい アーマー 盔甲 铠甲 铠 甲 装甲 护甲 갑옷 아머
Shoulderpad 肩甲 肩当て 护肩 어깨보호대
Bracer 护臂 籠手 护腕 小手 臂甲
Helmet 兜 ヘルメット 头盔 헬멧 투구
Cloth 布料 布 ぬの 面料 織物 织物 천 원단
Hem 下摆 衣摆 裾 すそ 밑단
Lining 裏地 里布 内衬 裡 内里 안감
Lace レース 蕾丝 花边 레이스
Frill フリル 荷叶边 褶边 褶 프릴
Embroidery 刺繍 刺绣 绣花 자수
Ribbon リボン りぼん 丝带 缎带 蝴蝶结 飘带 彩带 리본
Rope 紐 ひも ヒモ 绳子 绳 绳索 縄 ロープ 流苏绳 끈 줄 밧줄
Tassel 流苏 タッセル 房 穗 술장식
Tie ネクタイ 领带 넥타이
Bowtie 蝶ネクタイ 领结 나비넥타이
Scarf マフラー スカーフ 围巾 丝巾 领巾 스카프 목도리 머플러
Belt ベルト べると 腰带 皮带 帯 带子 束带 벨트 허리띠
Buckle バックル 扣子 带扣 卡扣 버클
Button ボタン ぼたん 纽扣 扣 钮扣 단추 버튼
Zipper ファスナー チャック ジッパー 拉链 지퍼
Pocket ポケット 口袋 兜 주머니 포켓
Shoes 靴 くつ シューズ 鞋子 鞋 高跟鞋 运动鞋 ハイヒール ヒール スニーカー ローファー 신발 구두 운동화
Sole 靴底 鞋底 밑창
Boots ブーツ 靴子 长靴 부츠
Sandals サンダル 凉鞋 下駄 草履 샌들
Slippers スリッパ 拖鞋 슬리퍼
Socks 靴下 くつした ソックス 袜子 袜 短袜 足袋 양말
Stockings ストッキング タイツ ニーソ ニーハイ ニーソックス 丝袜 黑丝 白丝 过膝袜 长袜 裤袜 スト 스타킹 니삭스
Gloves 手袋 てぶくろ グローブ 手套 장갑 글러브
Hat 帽子 ぼうし ハット 帽 キャップ 礼帽 모자
Crown 王冠 冠 クラウン 皇冠 ティアラ 왕관 티아라
Glasses 眼鏡 メガネ めがね 眼镜 墨镜 サングラス ゴーグル 护目镜 안경 선글라스 고글
Eyepatch 眼帯 眼罩 안대
Mask マスク 仮面 面具 口罩 假面 お面 마스크 가면
Headphones ヘッドホン ヘッドフォン ヘッドセット 耳机 耳麦 헤드폰 헤드셋
Earring イヤリング ピアス 耳环 耳饰 耳坠 耳钉 귀걸이 귀고리
Necklace ネックレス 项链 首飾り 목걸이
Pendant ペンダント 吊坠 挂坠 펜던트
Bracelet ブレスレット 腕輪 手镯 手链 手环 팔찌
Ring 指輪 リング 戒指 指环 반지 고리
Brooch ブローチ 胸针 徽章 バッジ 브로치 뱃지
Watch 腕時計 手表 腕表 時計 时钟 钟 손목시계 시계
Accessory アクセサリー アクセサリ アクセ 装飾品 装飾 装饰 装饰品 飾り かざり 饰品 配饰 饰 饰物 挂件 挂饰 小饰品 장신구 장식 액세서리 악세서리
Bell 鈴 すず 铃铛 铃 ベル 방울 종
Umbrella 傘 かさ 伞 雨伞 우산
Fan 扇子 扇 おうぎ 折扇 団扇 부채
Flower 花 はな 花朵 花瓣 花びら フラワー 꽃 꽃잎
Rose 薔薇 バラ 玫瑰 蔷薇 장미
Sakura 桜 さくら サクラ 樱花 樱 벚꽃
Lotus 蓮 莲花 莲 荷花 연꽃
Leaf 葉 葉っぱ 叶子 叶 树叶 잎 나뭇잎
Tree 木 树 树木 나무
Wood 木材 木头 木质 목재
Grass 草 くさ 草地 풀 잔디
Fruit 果物 水果 果实 과일
Food 食べ物 食物 料理 음식
Salad 沙拉 サラダ 샐러드
Cake ケーキ 蛋糕 케이크
Star 星 ほし 星星 スター 별
Starry 星空 星光
Moon 月 つき 月亮 月光 달
Sun 太陽 太阳 日 태양 해
Cloud 雲 云 云朵 구름
Sky 空 天空 そら 하늘
Snow 雪 ゆき 雪花 눈꽃
Ice 氷 冰 こおり 얼음
Water 水 みず 水面 물
Fire 火 炎 火焰 ほのお 불 불꽃
Lightning 雷 稲妻 闪电 雷电 번개
Wind 風 风 바람
Smoke 煙 烟 烟雾 연기
Heart ハート はーと 爱心 心形 心 하트
Butterfly 蝶 蝴蝶 ちょう 나비
Bird 鳥 鸟 小鸟 とり 새
Cat 猫 ねこ ネコ 猫咪 고양이
Dog 犬 狗 いぬ 小狗 강아지 개
Fox 狐 狐狸 きつね キツネ 여우
Wolf 狼 オオカミ 늑대
Rabbit 兎 うさぎ ウサギ 兔 兔子 토끼
Pig 猪 猪猪 小猪 豚 ぶた 돼지
Bear 熊 くま クマ 小熊 곰
Fish 魚 鱼 さかな 물고기
Dragon 竜 龙 ドラゴン 용 드래곤
Snake 蛇 へび 뱀
Horse 馬 马 うま 말
Gem 宝石 ほうせき ジュエル 寶石 晶石 宝珠 보석
Crystal 水晶 クリスタル 结晶 晶体 수정 크리스탈
Pearl 真珠 珍珠 パール 진주
Metal 金属 メタル 五金 金属件 금속 메탈
Iron 鉄 铁 钢 钢铁 철
Leather 革 かわ レザー 皮革 皮质 皮具 가죽
Rubber ゴム 橡胶 乳胶 ラバー 고무
Plastic プラスチック 塑料 플라스틱
Glass ガラス 玻璃 유리 글라스
Lens レンズ 镜片 렌즈
Fur 毛皮 ファー 皮毛 毛绒 绒毛 毛 け 털
Silk シルク 丝绸 丝 绢 비단 실크
Paper 紙 纸 종이
Stone 石 石头 돌
Weapon 武器 ぶき 兵器 ウェポン 무기
Sword 剣 けん 刀 かたな 剑 大剑 长剑 太刀 ソード 검 칼
Scabbard 鞘 剑鞘 刀鞘 칼집
Spear 槍 やり 长枪 长矛 矛 창
Bow 弓 ゆみ 弓箭 활
Arrow 矢 箭 箭矢 화살
Shield 盾 盾牌 シールド 방패
Staff 杖 つえ 法杖 ロッド 지팡이
Axe 斧 斧头 도끼
Hammer 锤 锤子 ハンマー 망치
Scythe 鎌 镰刀 镰 낫
Gun 銃 じゅう 枪 手枪 枪械 炮 大炮 ガン 총
Bullet 弾 子弹 弹 총알
Bag 鞄 かばん カバン バッグ 背包 包包 包 书包 リュック 가방 배낭
Book 本 书 书本 書 책
Phone 携帯 スマホ 手机 电话 핸드폰 휴대폰
Camera カメラ 相机 摄像机 카메라
Microphone マイク 麦克风 话筒 마이크
Guitar ギター 吉他 기타줄
Ruler 尺 尺子 定規 자막대
Wheel 車輪 轮子 轮 车轮 바퀴
Car 車 车 汽车 자동차
Chair 椅子 いす 의자
Table 机 桌子 桌 책상
Box 箱 はこ 箱子 盒子 盒 상자
Bottle 瓶 瓶子 병
Cup カップ 杯子 杯 컵
Key 鍵 钥匙 かぎ 열쇠
Chain 鎖 くさり チェーン 链条 锁链 链子 链 铁链 사슬 체인
Gear 歯車 齿轮 톱니
Machine 機械 机械 机器 メカ 기계
Robot ロボット 机器人 机甲 로봇
Pipe パイプ 管 管子 管道 파이프
Screw ねじ ネジ 螺丝 나사
Parts パーツ 部品 零件 部件 配件 부품 파츠
Prop 小物 道具 どうぐ 物件 小道具 소품 도구
Shuttlecock 羽子板 毽子
Toy おもちゃ 玩具 장난감
Doll 人形 にんぎょう 玩偶 娃娃 人偶 인형
Plush ぬいぐるみ 毛绒玩具 布偶
Ball ボール 球 球体 小球 玉 공 구슬
ColorBall 彩球
Candy 飴 キャンディ 糖果 糖 사탕
Flag 旗 旗帜 旗子 깃발
Letter 文字 もじ 字 文本 글자 문자
Number 数字 番号 숫자
Logo ロゴ 标志 标识 商标 로고
Emblem 紋章 徽记 家紋 纹章 エンブレム 문장
Label ラベル 标签 라벨
Sticker シール ステッカー 贴纸 スティッカー 스티커
Decal デカール 贴花 데칼
MagicCircle 魔法陣 魔法阵 法阵 마법진
Magic 魔法 まほう 法术 마법
Aura オーラ 气场 光效 오라
Ambient 環境 环境
AmbientOcclusion 环境光遮蔽 环境遮蔽
Highlight ハイライト はいらいと 高光 亮部 亮光 하이라이트
Shadow 影 かげ シャドウ シャドー 阴影 影子 投影 그림자
Shade 陰 阴 陰影色 暗部 暗面 暗 음영
Light 光 ひかり ライト 灯光 灯 灯条 光源 光线 빛 조명
Lamp ランプ 灯泡 路灯 램프
Glow 発光 发光 グロー 光晕 辉光 荧光 蛍光 발광
Emission 自发光 自発光 エミッション エミッシブ 이미션
Normal 法線 法线 ノーマル 法线贴图 法線マップ 노멀 노말
Specular スペキュラ スペキュラー 反射 镜面 镜面反射 스페큘러 반사
Roughness 粗糙度 粗糙 粗さ ラフネス 거칠기
Metallic 金属度 メタリック 메탈릭
Height 高度 高さ 높이
Bump 凹凸 バンプ 凹凸贴图 요철
Detail 细节 詳細 ディテール 디테일
Alpha 透明 透過 アルファ 透明度 半透明 투명 알파
Toon トゥーン トーン 卡通 渲染 툰
Ramp ランプマップ 渐变贴图 色阶
MatCap マットキャップ 材质捕捉
Sphere スフィア スフィアマップ 球面 球形 高光球 스피어
SphereMap 球面贴图 环境贴图
Diffuse 漫反射 ディフューズ 固有色 디퓨즈
Texture テクスチャー テクスチャ てくすちゃ 贴图 纹理 텍스처 텍스쳐 맵핑
Material 材質 材质 マテリアル 재질 머티리얼
Color 色 いろ カラー 颜色 色彩 색 색상 컬러
Pattern 模様 もよう 柄 花纹 图案 纹路 纹 纹样 紋 무늬 패턴
Stripe ストライプ 条纹 縞 しま 줄무늬
Check チェック 格子 格纹 체크
Dot ドット 水玉 圆点 点 도트
Line 線 线 ライン 线条 输郭線 라인 선
Outline 輪郭 轮廓 描边 轮廓线 アウトライン 외곽선
Edge エッジ 边 边缘 縁 フチ ふち 边框 테두리
Triangle 三角形 三角 삼각형
Square 四角 方形 正方形 四角形 사각형
Diamond 菱形 ダイヤ 钻石 다이아
Polygon 多边形 多角形 다각형
Circle 圆形 円 圆 圆圈 丸 まる 원형 원
Hexagon 六边形 六角形 六角 육각형
Cross 十字 十字架 クロス 십자가
Spiral 螺旋 渦 旋涡 나선
Effect エフェクト 特效 效果 効果 이펙트 효과
Gradient グラデーション グラデ 渐变 그라데이션
Noise ノイズ 噪声 噪点 噪波 노이즈
Mirror 鏡 镜子 镜 ミラー 거울
Screen 画面 屏幕 スクリーン 画面用 화면
Picture 絵 图片 图 画像 画 イラスト 照片 写真 그림 사진 이미지
Background 背景 はいけい 배경
Floor 床 地板 地面 ゆか 바닥
Wall 壁 墙 墙壁 かべ 벽
Door ドア 扉 门 문
Window 窓 窗 窗户 窗子 창문
Building 建物 建筑 楼 건물
House 家 房子 房屋 집
Room 部屋 房间 방
Stage ステージ 舞台 무대 스테이지
Road 道路 道 路 도로 길
Model モデル もでる 模型 모델
Character キャラクター キャラ 角色 人物 캐릭터
Girl 少女 女の子 女孩 女孩子 女子 소녀 여자아이
Boy 少年 男の子 男孩 男孩子 소년 남자아이
Woman 女性 女 여성 여자
Man 男性 男 남성 남자
Child 子供 孩子 小孩 幼 아이
Princess 姫 ひめ 公主 お姫様 공주
Queen 女王 여왕
King 王 国王 왕
Prince 王子 왕자
Knight 騎士 骑士 기사
Witch 魔女 まじょ 마녀
Maid メイド 女仆 메이드
Miko 巫女 무녀
Idol アイドル 偶像 아이돌
Demon 悪魔 恶魔 鬼 おに 魔 악마
Angel 天使 てんし 천사
God 神 神様 신
Ghost 幽霊 幽灵 유령
Common 共通 通用 公用 共用 공통 공용
Other その他 そのた 其他 其它 杂物 雑 杂 기타
Set セット 套装 一式 세트
Default 默认 默認 デフォルト 初始 初期 기본 기본값
Base ベース 基础 基本 底色 基底 베이스
Copy コピー 副本 复制 복사본 사본
Backup バックアップ 备份 백업
Old 旧 旧版 古い 이전 옛날
New 新規 新 新しい 新版 새로운
Modified 改 改変 修改 改良 修正 修 수정
Test テスト 测试 테스트
Fix 固定 고정
Temporary 仮 临时 임시
Version バージョン 版 版本 버전
Final 最终 最終 완성 최종
Complete 完成 完成版 完整
Unused 未使用 不要 没用 미사용
Alternate 差分 替换 差し替え 切替 切り替え 차분
Example 例 例子 サンプル 样本 예시
Left 左 ひだり 左边 左侧 왼쪽 좌측 왼 좌
Right 右 みぎ 右边 右侧 오른쪽 우측 오른 우
Upper 上 うえ 上部 上面 上段 上半 위쪽 윗 위
Lower 下 下部 下面 下段 下半 した 아래쪽 아래 밑
Front 前 前面 正面 まえ 前方 앞면 앞
Rear 後ろ 後 うしろ 后 后面 后方 背面 裏 뒤쪽 뒷면 뒤
Side 横 よこ 侧 侧面 旁 旁边 サイド 옆면 옆
Inner 内側 うちがわ 内 内侧 内部 里 里面 안쪽 내부 안
Outer 外側 そとがわ 外 外侧 外部 外面 바깥쪽 바깥 외부
Middle 中央 中心 中 中间 真ん中 가운데 중앙 중간
Both 両 两 双 両方 双方 양쪽
Half 半分 半 절반 반
All 全部 全 全て すべて 整体 所有 전부 전체
Part 部分 一部 일부
Big 大 大きい 큰 대형
Small 小 小さい ちび ミニ 迷你 小型 작은 소형
Long 長い 长 ロング 긴
Short 短い 短 ショート 짧은
Thick 太 厚 두꺼운
Thin 薄 细 細い 얇은
Bright 明 明るい 亮 밝은
Dark 黒め 深 深色 濃い ダーク 어두운
Pale 浅 浅色 淡 淡い 薄い 연한
Normally 普通 通常 ふつう 일반 보통
Special 特殊 特別 特别 특수
Red 赤色 赤 あか 红色 红 紅 レッド 빨간색 빨강 빨간
Blue 青色 青 あお 蓝色 蓝 ブルー 파란색 파랑 파란
LightBlue 水色 天蓝 浅蓝 하늘색
Cyan シアン 青绿 청록
Green 緑色 緑 みどり 绿色 绿 グリーン 초록색 초록 녹색
Yellow 黄色 黄 きいろ イエロー 노란색 노랑 노란
Purple 紫色 紫 むらさき パープル 보라색 보라
Pink 桃色 ピンク 粉色 粉红 粉 桃 분홍색 분홍 핑크
Orange 橙色 橙 オレンジ 橘色 橘 주황색 주황
Brown 茶色 茶 棕色 褐色 棕 咖啡色 ブラウン 갈색
Black 黒色 黒 くろ 黑色 黑 ブラック 墨 검은색 검정색 검정 검은
White 白色 白 しろ ホワイト 하얀색 흰색 하양 하얀 흰
Gray 灰色 灰 グレー グレイ 회색
Gold 金色 金 きん ゴールド 黄金 금색 황금 금
Silver 銀色 銀 ぎん 银色 银 シルバー 은색 은
Rainbow 虹 彩虹 虹色 七彩 무지개
Colorful 彩色 カラフル 多彩 컬러풀
Skirtless 无裙
No 無し なし 无 無 ナシ 没有 없음
With 有り あり 有 있음
On オン 开 켜짐
Off オフ 关 꺼짐
Open 開 打开 张开 열림
Closed 閉 闭 关闭 닫힘
Smile 笑 笑顔 笑い 微笑 笑脸 웃음 미소
Angry 怒 怒り 生气 화남
Sad 悲しい 悲 悲伤 難過 슬픔
Surprise 驚き びっくり 惊讶 惊 놀람
Shy 羞 羞涩 부끄
Sleep 寝 睡 睡觉 睡眠 수면
Day 昼 白天 日间 낮
Night 夜晚 夜 よる 夜间 밤
Morning 朝 早晨 아침
Spring 春 はる 春天 봄
Summer 夏 なつ 夏天 夏日 夏季 여름
Autumn 秋 あき 秋天 가을
Winter 冬 ふゆ 冬天 冬季 겨울
Christmas クリスマス 圣诞 圣诞节 크리스마스
Halloween ハロウィン 万圣节 할로윈
NewYear 正月 新年 春节 새해
Wedding 結婚 婚纱 婚礼 ウェディング 花嫁 花嫁衣装 웨딩
Casual 私服 便服 常服 休闲 平常服 사복 평상복
School 学校 学園 学园 校园 학교 학원
Battle 戦闘 战斗 전투
Race レース用 赛车 レーシング
Sport 運動 体操 运动 体育 스포츠 운동
Hero 英雄 ヒーロー 영웅
World 世界 세계
Dream 夢 梦 梦幻 꿈
Love 愛 爱 恋 사랑
Physics 物理 물리
Collision 碰撞 충돌
Motion モーション 动作 动 모션 동작
Pose ポーズ 姿势 포즈
Left1 一左
HatsuneMiku 初音ミク 初音未来 하츠네미쿠
Miku ミク みく 미쿠
KagamineRin 鏡音リン 镜音铃
KagamineLen 鏡音レン 镜音连
MegurineLuka 巡音ルカ 巡音流歌
Kaito カイト
Meiko メイコ
GenshinImpact 原神 원신
HonkaiStarRail 崩坏星穹铁道 星穹铁道 崩壊スターレイル スターレイル 붕괴스타레일 스타레일
Honkai 崩坏 崩壊 崩坏三 붕괴
ZenlessZoneZero 绝区零 ゼンレスゾーンゼロ 젠레스존제로
WutheringWaves 鸣潮 鳴潮 명조
ArknightsEndfield 明日方舟终末地 终末地 엔드필드
Arknights 明日方舟 アークナイツ 명일방주
BlueArchive ブルーアーカイブ ブルアカ 蔚蓝档案 碧蓝档案 블루아카이브
AzurLane 碧蓝航线 アズールレーン 벽람항로
GirlsFrontline 少女前线 소녀전선
Touhou 東方 东方 동방
Vocaloid ボーカロイド ボカロ 보컬로이드
Vtuber バーチャル 虚拟主播 버튜버
Firefly 流萤 ホタル 蛍 萤火虫 반디
"""
_NUMBERS = {"一": "1", "二": "2", "三": "3", "四": "4", "五": "5", "六": "6", "七": "7", "八": "8", "九": "9", "十": "10",
            "零": "0", "〇": "0"}
# Forms used in Japan only, as the simplified Chinese character of the same meaning.
_JAPANESE = dict(zip(
    map(ord, "髪黒顔歯桜剣竜円帯広変発絵図雑緑銭鉄戦獣霊氷巻縁続辺単両様検県売読実写真鶏亀薬楽斉斎関対断駅沢択訳釈壊懐経軽茎径気斬歩団弾禅営厳覚学挙従縦渋焼粋酔砕雑権勧観歓"
                    "暁悪亜圧囲医栄芸仮価拡殻缶巌陥館帰亀偽戯犠旧拠峡狭暁駆勲恵鶏倹険圏献顕験砿号国済剤殺参桟惨賛残糸児湿釈収獣粛処緒奨証乗浄剰畳縄嬢譲醸触嘱図穂随髄枢数声静窃摂専浅潜繊践銭禅双壮捜挿巣装総聡騒増臓蔵属堕体対滞滝担胆遅昼鋳庁聴鎮逓鉄転点伝灯当党盗稲闘独弐悩脳覇拝廃麦髪抜蛮秘浜敏仏併並変辺弁舗宝豊没翻満黙弥訳薬与予余誉揺様謡来頼乱覧竜両猟塁励礼隷霊齢恋炉労楼禄湾"),
    "发黑颜齿樱剑龙圆带广变发绘图杂绿钱铁战兽灵冰卷缘续边单两样检县卖读实写真鸡龟药乐齐斋关对断驿泽择译释坏怀经轻茎径气斩步团弹禅营严觉学举从纵涩烧粹醉碎杂权劝观欢"
    "晓恶亚压围医荣艺假价扩壳罐岩陷馆归龟伪戏牺旧据峡狭晓驱勋惠鸡俭险圈献显验矿号国济剂杀参栈惨赞残丝儿湿释收兽肃处绪奖证乘净剩叠绳娘让酿触嘱图穗随髓枢数声静窃摄专浅潜纤践钱禅双壮搜插巢装总聪骚增脏藏属堕体对滞泷担胆迟昼铸厅听镇递铁转点传灯当党盗稻斗独贰恼脑霸拜废麦发拔蛮秘滨敏佛并并变边辨铺宝丰没翻满默弥译药与预余誉摇样谣来赖乱览龙两猎垒励礼隶灵龄恋炉劳楼禄湾"))


def _plain(text):
    """One form for traditional, simplified and Japanese characters, full width letters and long vowels."""
    text = unicodedata.normalize("NFKC", unicodedata.normalize("NFC", text or ""))
    return han_table.simplified(text.translate(_JAPANESE))


_english = {}


def _words():
    if not _english:
        for line in _WORDS.split("\n"):
            for word in line.split()[1:]:
                _english.setdefault(_plain(word), line.split()[0])
    return _english


_FIRST = "g kk n d tt r m b pp s ss - j jj ch k t p h".split()
_MIDDLE = "a ae ya yae eo e yeo ye o wa wae oe yo u wo we wi yu eu ui i".split()
_LAST = ["", "k", "k", "k", "n", "n", "n", "t", "l", "k", "m", "l", "l", "l", "p", "l", "m", "p", "p", "t", "t", "ng",
         "t", "t", "k", "t", "p", "t"]
_LONGEST = 12
# Common in names of people and places.
_IN_NAMES = set("爱心日月天本点星云花风水火石木王马龙春夏秋冬夜明太神空雪光冰雷梦世金银玉红白青黑紫鸟虎熊凤家门田林")
_PARTICLES = ("の", "的", "之", "と", "を", "用")


def _kind(ch):
    if "\u3041" <= ch <= "\u30ff" and ch != "\u30fb":
        return "kana"
    if "\uac00" <= ch <= "\ud7a3":
        return "hangul"
    if "\u4e00" <= ch <= "\u9fff":
        return "han"
    return ""


def _spell(text, kind):
    if kind == "kana":
        return _kana_to_romaji(text).capitalize()
    if kind == "han":
        return "".join(han_table.reading(c) or "u{:x}".format(ord(c)) for c in text).capitalize()
    out = ""
    for ch in text:
        first, rest = divmod(ord(ch) - 0xAC00, 588)
        out += _FIRST[first].replace("-", "") + _MIDDLE[rest // 28] + _LAST[rest % 28]
    return out.capitalize()


def _cut(text):
    """[(piece, English or None)] of a run without ASCII. Fewest unexplained characters, then fewest pieces."""
    words, n = _words(), len(text)
    best = [(0, 0, None)] + [None] * n
    for end in range(1, n + 1):
        options = []
        for start in range(max(0, end - _LONGEST), end):
            piece, before = text[start:end], best[start]
            if piece in words:
                cost = 0
                if len(piece) == 1 and _kind(piece) in ("hangul", "kana"):
                    # One syllable is mostly a part of another word, unless it stands alone.
                    cost = 0 if n == 1 else 0.9
                elif len(piece) == 2 and _kind(piece[0]) == "kana" and n > 2:
                    cost = 1.2
                elif len(piece) == 1:
                    cost = 0.01
                options.append((before[0] + cost, before[1] + 1, (start, words[piece])))
        last = text[end - 1]
        free = 0.1 if last in _PARTICLES and 1 < end < n else 1
        options.append((best[end - 1][0] + free, best[end - 1][1] + 1,
                        (end - 1, "" if free < 1 else _NUMBERS.get(last) if end == n and n > 1 else None)))
        best[end] = min(options, key=lambda o: o[:2])
    out, end = [], n
    while end:
        start, word = best[end][2]
        out.append((text[start:end], word))
        end = start
    out.reverse()
    for i, (piece, word) in enumerate(out):  # a name such as Aimisi, not "love" and two leftovers
        if word and piece in _IN_NAMES and any(0 <= k < len(out) and out[k][1] is None and _kind(out[k][0]) == "han"
                                               for k in (i - 1, i + 1)):
            out[i] = (piece, None)
    return out


def words_of(name):
    """The name as a list of (piece, is a known word or ASCII)."""
    text = _plain(name)
    out = []
    for run in re.findall(r"[\x00-\x7f]+|[^\x00-\x7f]+", text):
        if run.isascii():
            out.append((run, True))
            continue
        spell, kind = "", ""
        for piece, word in _cut(run) + [("", "")]:
            if word is None and _kind(piece) == kind and spell:
                spell += piece
                continue
            if spell:
                out.append((_spell(spell, kind), False))
                spell = ""
            if word is None:
                kind = _kind(piece)
                if kind:
                    spell = piece
                else:
                    plain = unicodedata.normalize("NFKD", piece).encode("ascii", "ignore").decode()
                    out.append((plain or ("u{:x}".format(ord(piece)) if piece.isalnum() else "_"), True))
            elif word:
                out.append((word, True))
    return out


def english(name, fallback="Texture"):
    """`name` (without its extension) as plain letters, digits, "_", "-" and "."; ASCII parts stay as they are."""
    out, last_word = "", False
    for part, _known in words_of(name):
        ours = part[:1].isupper() and part.isalnum()
        if ours and out[-1:].isalpha() and not last_word:
            out += "_"
        elif last_word and part[:1].isalpha() and not ours:
            out += "_"
        elif last_word and part.isalnum() and part.isupper() and part.isascii():
            out += "_"
        out += part
        last_word = ours
    out = out.replace("+", "_plus")
    out = re.sub(r"[^A-Za-z0-9_.-]+", "_", out)
    out = re.sub(r"_{2,}", "_", out).strip("_. -")[:100].rstrip("_. -")
    if not re.search(r"[A-Za-z]", out):
        out = fallback + ("_" + out if out else "")
    if re.match(r"(?i)(con|prn|aux|nul|com\d|lpt\d)(\.|$)", out):  # names Windows keeps for itself
        out = "_" + out
    return out
