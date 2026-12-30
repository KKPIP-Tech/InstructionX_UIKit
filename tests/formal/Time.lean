/- 媒体时间的有理数模型。允许负值、亚像素及窗外拖动，不对锚点施加屏幕边界。
   只要求正时间窗和正显示宽度。项目段左闭右开，停帧的逆像是一段而不是单点。 -/
namespace IXTime

def atPixel (start span width x : Rat) := start + x * span / width
def pixel (start span width t : Rat) := (t - start) * width / span

theorem to_pixel (s d w x : Rat) (hd : d ≠ 0) (hw : w ≠ 0) :
    pixel s d w (atPixel s d w x) = x := by
  unfold pixel atPixel
  have h : s + x * d / w - s = x * d / w := by grind
  rw [h, Rat.div_mul_cancel hw, Rat.mul_div_cancel hd]

theorem to_time (s d w t : Rat) (hd : d ≠ 0) (hw : w ≠ 0) :
    atPixel s d w (pixel s d w t) = t := by
  unfold pixel atPixel
  rw [Rat.div_mul_cancel hd, Rat.mul_div_cancel hw]
  grind

def zoom (anchor k t : Rat) := anchor + (t - anchor) / k

theorem anchor_preserved (s e w x k : Rat) :
    let a := atPixel s (e-s) w x
    atPixel (zoom a k s) (zoom a k e - zoom a k s) w x = a := by
  simp only [atPixel,zoom,Rat.div_def]
  grind

theorem zoom_duration (s e k a : Rat) :
    zoom a k e - zoom a k s = (e-s) / k := by
  simp only [zoom,Rat.div_def]
  grind

def convert (s origin speed t : Rat) := origin + (t - s) * speed
def inverse (s origin speed t : Rat) := s + (t - origin) / speed

theorem nonzero_speed (s origin speed t : Rat) (h : speed ≠ 0) :
    inverse s origin speed (convert s origin speed t) = t := by
  unfold inverse convert
  have cancel : origin + (t - s) * speed - origin = (t - s) * speed := by grind
  rw [cancel,Rat.mul_div_cancel h]
  grind

theorem freeze (s origin t : Rat) : convert s origin 0 t = origin := by
  unfold convert
  grind

def inside (s e t : Rat) := decide (s ≤ t ∧ t < e)

theorem excluded_end (s e : Rat) : inside s e e = false := by simp [inside]

theorem empty_span (s t : Rat) : inside s s t = false := by
  simp [inside]
  grind

theorem negative_floor (a b : Int) (hb : 0 < b) (ha : -b ≤ a) (hn : a < 0) :
    a / b = -1 := by
  have upper : a / b < 0 := (Int.ediv_lt_iff_lt_mul hb).mpr (by simpa)
  have lower : -1 ≤ a / b := (Int.le_ediv_iff_mul_le hb).mpr (by simpa)
  omega

theorem frame_interval (a b f : Int) (hb : 0 < b) :
    a / b = f ↔ f * b ≤ a ∧ a < (f+1)*b := by
  rw [← Int.le_ediv_iff_mul_le hb, ← Int.ediv_lt_iff_lt_mul hb]
  omega

def signed (n : Nat) : Int := if n % 2 = 0 then ↑(n/2) else -(↑(n/2)+1)
def code (z : Int) : Nat := if z < 0 then 2*z.natAbs-1 else 2*z.toNat

theorem signed_roundtrip (z : Int) : signed (code z) = z := by
  unfold signed code
  split <;> split <;> omega

def pair (r : Rat) := [code r.num, r.den]

def query : List Nat → Option (List Nat)
  | [0,n,d,f,g] =>
    if 0 < d ∧ 0 < f ∧ 0 < g then
      let t := mkRat (signed n) d
      some [0,code ((t * mkRat f g).floor)]
    else none
  | [1,j,n,f,g,w,x,y,b,c] =>
    if 0 < n ∧ 0 < f ∧ 0 < g ∧ 0 < w ∧ 0 < y ∧ 0 < b ∧ 0 < c then
      let s := mkRat (signed j * g) f
      let d := mkRat (n * g) f
      let px := mkRat (signed x) y
      let a := atPixel s d w px
      let k := mkRat b c
      let lo := zoom a k s
      let hi := zoom a k (s+d)
      some ([1] ++ pair a ++ pair (pixel s d w a) ++ pair lo ++ pair hi ++
        pair (atPixel lo (hi-lo) w px))
    else none
  | [2,j,n,speed,den,offset] =>
    if 0 < n ∧ 0 < den then
      let s := Rat.ofInt (signed j)
      let v := mkRat (signed speed) den
      let t := s + Rat.ofInt (signed offset)
      if inside s (s+n) t then
        let z := convert s 84 v t
        some ([2,1] ++ pair z ++ (if v = 0 then [1] else 0 :: pair (inverse s 84 v z)))
      else some [2,0]
    else none
  | [3,n,t] => some [3,(inside 0 n (Rat.ofInt (signed t))).toNat]
  | _ => none

def replay (rows : List (List Nat)) := rows.mapM query

def cases : List (List (List Nat)) :=
  ([1,2,3,4,5].map fun den =>
    [0,1,2,7,69,80,82].map fun offset => [2,21,41,if den = 3 then 0 else den,den,offset]) ++
  ([1,719,3840].map fun w =>
    [1,0,w,2*w,2*w+4].map fun x => [1,51,41,30000,1001,w,x,1,7,3]) ++
  ([1,1001,48000].map fun d => [0,1,2,3,5,1000001].map fun n => [0,n,d,24,1]) ++
  [[[3,0,0],[3,1,0],[3,1,2]]]

#print axioms to_pixel
#print axioms to_time
#print axioms anchor_preserved
#print axioms zoom_duration
#print axioms nonzero_speed
#print axioms freeze
#print axioms excluded_end
#print axioms empty_span
#print axioms negative_floor
#print axioms frame_interval
#print axioms signed_roundtrip

end IXTime
