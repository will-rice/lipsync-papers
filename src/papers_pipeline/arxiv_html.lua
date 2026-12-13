-- Clean pandoc's reading of arXiv's LaTeXML HTML for GitHub markdown.

-- LaTeXML lays out numbered equations as tables. Pandoc would write them as
-- pipe tables wrapping a math fence, which GitHub cannot render, so each
-- equation row becomes display math with its number as a \tag. A pipe table
-- cell holds one line, and pandoc writes "[TABLE]" in place of a table it
-- cannot fit, so in any other table display math becomes inline and each
-- cell's paragraphs and line breaks are joined with spaces.
function Table(table_)
  if not table_.classes:includes("ltx_eqn_table") then
    local rows = { table_.head.rows, table_.foot.rows }
    for _, body in ipairs(table_.bodies) do
      table.insert(rows, body.head)
      table.insert(rows, body.body)
    end
    for _, section in ipairs(rows) do
      for _, row in ipairs(section) do
        for _, cell in ipairs(row.cells) do
          local line = pandoc.utils.blocks_to_inlines(cell.contents, { pandoc.Space() })
          cell.contents = { pandoc.Plain(line) }
        end
      end
    end
    return table_:walk({
      Math = function(math)
        return pandoc.Math("InlineMath", math.text)
      end,
      LineBreak = function()
        return pandoc.Space()
      end,
      SoftBreak = function()
        return pandoc.Space()
      end,
      -- LaTeXML's paragraphs inside a cell box are spans, not blocks.
      Inlines = function(inlines)
        for index = #inlines - 1, 1, -1 do
          local this, next = inlines[index], inlines[index + 1]
          if this.t == "Span" and next.t == "Span"
            and this.classes:includes("ltx_p") and next.classes:includes("ltx_p")
          then
            inlines:insert(index + 1, pandoc.Space())
          end
        end
        return inlines
      end,
    })
  end
  local equations = {}
  for _, body in ipairs(table_.bodies) do
    for _, row in ipairs(body.body) do
      local parts, number = {}, nil
      for _, cell in ipairs(row.cells) do
        pandoc.Blocks(cell.contents):walk({
          Math = function(math)
            table.insert(parts, math.text)
          end,
          Str = function(str)
            number = str.text:match("^%((.+)%)$") or number
          end,
        })
      end
      if #parts > 0 then
        local tex = table.concat(parts, " ")
        if number then
          tex = tex .. " \\tag{" .. number .. "}"
        end
        table.insert(equations, pandoc.Para({ pandoc.Math("DisplayMath", tex) }))
      end
    end
  end
  return equations
end

-- Anchors inside the arXiv page do not exist in the markdown, titles carry
-- arXiv's section breadcrumbs, and data links are "download this listing"
-- buttons that repeat the listing's text.
function Link(link)
  if link.target:sub(1, 1) == "#" then
    return link.content
  end
  if link.target:sub(1, 5) == "data:" then
    return {}
  end
  link.title = ""
  return link
end

-- LaTeXML's placeholder alt text; the figure caption follows the image.
function Image(image)
  if pandoc.utils.stringify(image.caption) == "Refer to caption" then
    image.caption = {}
  end
  return image
end
