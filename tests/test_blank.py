import pocket


def test_blank_takes_its_color_by_name():
    for color, pixel in (("black", (0, 0, 0)), ("paper", (255, 254, 250))):
        image, _ = pocket.blank(color=color)
        assert image.getpixel((0, 0)) == pixel
