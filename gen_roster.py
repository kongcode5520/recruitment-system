# -*- coding: utf-8 -*-
"""
生成可导入的四万人学生名单（CSV，每行：学号,姓名,性别,班级）。

学号编码规则：2202 + 年级末位(3~6) + 0 + 序号(4~5位)
  23级 → 220230xxxx / 24级 → 220240xxxx / 25级 → 220250xxxx / 26级 → 220260xxxx

注意：seed.py 演示数据已占用 25/26 级的 0001~0010，
      因此这两级名单从序号 0011 开始，保证 4 万个账号全部是新账号。
输出目录：roster/
  学生名单_23级.csv ... 学生名单_26级.csv（各 1 万行，便于分批导入）
  学生名单_全部4万.csv（4 万行一次导入）
"""
import csv
import os
import random

random.seed(2026)  # 固定种子：每次生成完全相同的名单，便于复现

SURNAMES = (
    "王李张刘陈杨黄赵吴周徐孙马朱胡郭何林罗高郑梁谢宋唐许韩冯邓曹彭曾肖田董潘袁蔡蒋余于杜叶程苏魏吕丁任沈姚卢姜崔钟谭陆汪范金石廖贾夏韦付方白邹孟熊秦邱江尹薛闫段雷侯龙史陶黎贺顾毛郝龚邵万钱严覃武戴莫孔向汤"
)
MALE_NAMES = (
    "伟强军磊勇杰涛斌波辉鹏华军洋飞鑫宇浩轩辰皓明亮志博文凯俊峰龙昊睿诚旭晨浩然子豪思远建国立冬志远天佑家豪"
    "浩轩博文子墨泽宇景行明哲致远承志弘毅"
)
FEMALE_NAMES = (
    "芳娟敏静丽娜燕婷雪梅琳晶云香兰霞玉萍红慧颖婉婷思琪雨桐梦洁佳怡欣然若曦诗涵雅静晓萌乐怡书妍芷若清妍"
    "安然知夏慕晴语嫣梓萱"
)

GRADES = {  # 年级末位 → (前缀, 起始序号)。25/26 级避开 seed 占用的 0001~0010
    3: ("220230", 1),
    4: ("220240", 1),
    5: ("220250", 11),
    6: ("220260", 11),
}
PER_GRADE = 10000  # 每级 1 万人，共 4 万

OUT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "roster")


def rand_name():
    """返回 (姓名, 性别)：名字池与性别对应，避免出现『婷+男』这类穿帮组合。"""
    if random.random() < 0.52:
        pool, gender = MALE_NAMES, "男"
    else:
        pool, gender = FEMALE_NAMES, "女"
    name = random.choice(pool)
    # 部分人用双字名 + 姓，避免全同名过于集中
    return random.choice(SURNAMES) + name[: random.choice((1, 2, 2, 2))], gender


def gen_grade(final_digit):
    prefix, start = GRADES[final_digit]
    rows = []
    for i in range(start, start + PER_GRADE):
        sno = f"{prefix}{i:04d}" if i <= 9999 else f"{prefix}{i}"
        name, gender = rand_name()
        # 按学院分班：每 500 人一个班 → 每级 20 个班
        cls = f"{(i - 1) // 500 + 1:02d}班"
        rows.append((sno, name, gender, f"202{final_digit}级{cls}"))
    return rows


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    all_rows = []
    for digit in (3, 4, 5, 6):
        rows = gen_grade(digit)
        all_rows.extend(rows)
        path = os.path.join(OUT_DIR, f"学生名单_2{digit}级.csv")
        with open(path, "w", newline="", encoding="utf-8-sig") as f:
            csv.writer(f).writerows(rows)  # utf-8-sig：Excel 直接打开不乱码
        print(f"{path}  {len(rows)} 行")

    path = os.path.join(OUT_DIR, "学生名单_全部4万.csv")
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        csv.writer(f).writerows(all_rows)
    print(f"{path}  {len(all_rows)} 行")

    # 自检：学号格式、无重复
    import re
    pat = re.compile(r"^2202[3-6]0\d{4,5}$")
    snos = [r[0] for r in all_rows]
    assert all(pat.match(s) for s in snos), "存在格式不合规的学号"
    assert len(set(snos)) == len(snos), "名单内学号重复"
    assert len(all_rows) == 40000, "总行数不是 4 万"
    print("自检通过：40000 行，学号格式合规且无重复")


if __name__ == "__main__":
    main()
