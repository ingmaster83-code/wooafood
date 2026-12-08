# frozen_string_literal: true
# 우아칼로리: 음식 종류별 · 영양 순위 · 브랜드별 칼로리 목록 페이지
require_relative 'hub_common'

module WooaLists
  SOURCE = '식품의약품안전처·농촌진흥청 영양성분 데이터 기준이며 100g(음료는 100ml)당 값입니다. 1회 제공량이 아니므로 실제 섭취량에 맞춰 계산하세요. 조리법과 매장에 따라 다를 수 있습니다.'

  # key => [표시명, 필드, 정렬]
  RANKS = {
    'low-kcal' => ['칼로리 낮은', 'energy', :asc],
    'high-kcal' => ['칼로리 높은', 'energy', :desc],
    'high-protein' => ['단백질 많은', 'protein', :desc],
    'low-sugar' => ['당류 적은', 'sugar', :asc],
    'high-sugar' => ['당류 많은', 'sugar', :desc],
    'low-sodium' => ['나트륨 적은', 'sodium', :asc],
    'high-sodium' => ['나트륨 많은', 'sodium', :desc]
  }.freeze
  UNIT = { 'energy' => 'kcal', 'protein' => 'g', 'sugar' => 'g', 'sodium' => 'mg' }.freeze
  FIELD = { 'energy' => '칼로리', 'protein' => '단백질', 'sugar' => '당류', 'sodium' => '나트륨' }.freeze

  def self.val(food, key)
    s = food[key].to_s.delete(',')
    s =~ /\A-?\d+(\.\d+)?\z/ ? s.to_f : nil
  end

  def self.show(value, key)
    return '-' if value.nil?

    "#{value == value.to_i ? value.to_i : value.round(1)}#{UNIT[key]}"
  end

  def self.label(food)
    food['foodName'].to_s.tr('_', ' ')
  end

  class Generator < Jekyll::Generator
    safe true
    priority :low

    def generate(site)
      path = File.join(site.source, '_rawdata/food.json')
      return unless File.exist?(path)

      @site = site
      @made = 0
      raw = JSON.parse(File.read(path, encoding: 'utf-8')).reject { |f| f['slug'].to_s.empty? || f['foodName'].to_s.empty? }
      foods = raw.uniq { |f| [f['foodName'], f['company'], f['energy']] }
      @kind_urls = {}
      @brand_urls = {}

      cats = foods.group_by { |f| f['category'].to_s }.reject { |k, _| k.empty? }
      kind_links = {}
      cats.each do |cat, list|
        kinds = list.group_by { |f| f['subCategory'].to_s }.reject { |k, l| k.empty? || k == '해당없음' || l.size < 5 }
        used = Hash.new(0)
        urls = kinds.keys.sort.to_h do |k|
          base = WooaHub.slugify("#{cat}-#{k}")
          used[base] += 1
          [k, "/kind/#{used[base] > 1 ? "#{base}-#{used[base]}" : base}/"]
        end
        chips = kinds.map { |k, l| [k, l.size, urls[k]] }.sort_by { |_, n, _| -n }
        kinds.each do |k, l|
          @kind_urls[[cat, k]] = urls[k]
          list_page(urls[k][1..-2], k, l, [['음식 종류', '/kind/'], [cat, nil], [k, nil]], section("#{cat}의 다른 종류", WooaHub.chips(chips.reject { |n, _, _| n == k }.first(30))))
          rank_pages(urls[k][1..-2], k, l, [['음식 종류', '/kind/'], [k, urls[k]]]) if l.size >= 25
        end
        cslug = WooaHub.slugify(cat)
        rank_pages("rank/#{cslug}", cat, list, [['영양 순위', '/rank/'], [cat, nil]]) if list.size >= 10
        kind_links[cat] = chips
      end

      brand_pages(foods)
      index_pages(cats, kind_links)
      link_back(site, raw, kind_links)
      Jekyll.logger.info 'ListGenerator:', "종류·순위·브랜드 페이지 #{@made}개"
    end

    private

    def add(dir, title, desc, body)
      body << %(<p class="hub-note">#{WooaHub.h(SOURCE)}</p>)
      @site.pages << WooaHub::Page.new(@site, dir, title, desc[0, 155], body)
      @made += 1
    end

    def crumb(parts)
      s = +%(<nav class="breadcrumb"><a href="/">홈</a>)
      parts.each do |text, url|
        s << '<span>›</span>'
        s << (url ? %(<a href="#{WooaHub.h(url)}">#{WooaHub.h(text)}</a>) : %(<span>#{WooaHub.h(text)}</span>))
      end
      s << '</nav>'
    end

    def head(title, sub, lead)
      %(<div class="hub-header"><h1>#{WooaHub.h(title)}</h1><p>#{WooaHub.h(sub)}</p></div><p class="hub-lead">#{WooaHub.h(lead)}</p>)
    end

    def section(title, inner)
      %(<div class="hub-section"><h2>#{WooaHub.h(title)}</h2>#{inner}</div>)
    end

    def table(list, numbered: false)
      s = +%(<div class="hub-table-wrap"><table class="hub-table"><thead><tr>#{'<th>순위</th>' if numbered}<th>음식</th><th>브랜드</th><th>칼로리</th><th>단백질</th><th>당류</th><th>나트륨</th></tr></thead><tbody>)
      list.each_with_index do |f, i|
        s << '<tr>'
        s << "<td>#{i + 1}</td>" if numbered
        s << %(<td><a href="/food/#{WooaHub.h(f['slug'])}/">#{WooaHub.h(WooaLists.label(f))}</a></td><td>#{WooaHub.h(f['company'].to_s.empty? ? '-' : f['company'])}</td>)
        %w[energy protein sugar sodium].each { |k| s << "<td>#{WooaLists.show(WooaLists.val(f, k), k)}</td>" }
        s << '</tr>'
      end
      s << '</tbody></table></div>'
    end

    def averages(list)
      %w[energy protein sugar sodium].filter_map do |k|
        vals = list.filter_map { |f| WooaLists.val(f, k) }
        next if vals.size < 3

        [k, vals.sum / vals.size, vals.min, vals.max]
      end
    end

    def facts(avg)
      lines = avg.map { |k, a, lo, hi| "#{FIELD[k]} 평균 #{WooaLists.show(a.round(1), k)} (#{WooaLists.show(lo, k)} ~ #{WooaLists.show(hi, k)})" }
      return '' if lines.empty?

      %(<ul class="hub-facts">#{lines.map { |l| "<li>#{WooaHub.h(l)}</li>" }.join}</ul>)
    end

    def list_page(dir, name, list, crumbs, extra)
      avg = averages(list)
      kcal = avg.find { |a| a[0] == 'energy' }
      sorted = list.sort_by { |f| WooaLists.label(f) }
      lead = "#{name} #{WooaHub.comma(list.size)}종의 영양성분입니다. "
      lead += "100g(ml)당 평균 #{WooaLists.show(kcal[1].round, 'energy')}이며 #{WooaLists.show(kcal[2], 'energy')}부터 #{WooaLists.show(kcal[3], 'energy')}까지 있습니다." if kcal
      body = +crumb(crumbs)
      body << head("#{name} 칼로리", "#{WooaHub.comma(list.size)}종", lead)
      body << WooaHub::AD
      body << facts(avg)
      body << table(sorted.first(120))
      body << %(<p class="hub-note">전체 #{WooaHub.comma(list.size)}종 중 120종을 이름순으로 보여줍니다.</p>) if list.size > 120
      body << extra
      faq = []
      faq << ["#{name} 칼로리는 얼마인가요?", "100g(ml)당 평균 약 #{WooaLists.show(kcal[1].round, 'energy')}입니다. 제품에 따라 #{WooaLists.show(kcal[2], 'energy')}~#{WooaLists.show(kcal[3], 'energy')}입니다."] if kcal
      low = list.select { |f| WooaLists.val(f, 'energy') }.min_by(3) { |f| WooaLists.val(f, 'energy') }
      faq << ["#{name} 중 칼로리가 낮은 것은?", low.map { |f| "#{WooaLists.label(f)}(#{WooaLists.show(WooaLists.val(f, 'energy'), 'energy')})" }.join(', ')] unless low.empty?
      body << WooaHub.faq(faq)
      add(dir, "#{name} 칼로리·영양성분 #{WooaHub.comma(list.size)}종", lead, body)
    end

    def rank_pages(dir, name, list, crumbs)
      made = RANKS.filter_map do |key, (label, field, order)|
        scored = list.filter_map { |f| v = WooaLists.val(f, field); [f, v] if v }
        next if scored.size < 10 || scored.map(&:last).uniq.size < 5

        scored.sort_by! { |f, v| [order == :asc ? v : -v, WooaLists.label(f)] }
        [key, label, field, scored]
      end
      tabs = made.map { |key, label, _, scored| [label, scored.size, "/#{dir}/#{key}/"] }
      made.each do |key, label, field, scored|
        top = scored.first(30).map(&:first)
        title = "#{label} #{name} 순위"
        lead = "#{name} #{WooaHub.comma(scored.size)}종 중 #{label} 순서로 #{top.size}종입니다. " \
               "1위는 #{WooaLists.label(top[0])}(#{WooaLists.show(WooaLists.val(top[0], field), field)})입니다."
        body = +crumb(crumbs + [[label, nil]])
        body << head(title, "100g(ml)당 #{FIELD[field]} 기준", lead)
        body << WooaHub::AD
        body << table(top, numbered: true)
        body << section("#{name} 다른 기준", WooaHub.chips(tabs.reject { |_, _, u| u.end_with?("/#{key}/") }))
        body << WooaHub.faq([["#{label} #{name}#{WooaHub.josa(name, '은', '는').sub(name, '')} 무엇인가요?",
                              top.first(5).map { |f| "#{WooaLists.label(f)}(#{WooaLists.show(WooaLists.val(f, field), field)})" }.join(', ')]])
        add("#{dir}/#{key}", "#{title} TOP #{top.size}", lead, body)
      end
      (@rank_tabs ||= {})[name] = tabs
    end

    def brand_pages(foods)
      brands = foods.group_by { |f| f['company'].to_s.strip }.select { |k, l| !k.empty? && k != '해당없음' && l.size >= 5 }
      used = Hash.new(0)
      brands.keys.sort.each do |b|
        base = WooaHub.slugify(b)
        used[base] += 1
        @brand_urls[b] = "/brand/#{used[base] > 1 ? "#{base}-#{used[base]}" : base}/"
      end
      brands.each do |brand, list|
        url = @brand_urls[brand]
        kinds = list.group_by { |f| f['subCategory'].to_s }.select { |k, l| !k.empty? && k != '해당없음' && l.size >= 8 }
        kinds = {} if kinds.size == 1 && kinds.values.first.size == list.size
        chips = kinds.map { |k, l| [k, l.size, "#{url}#{WooaHub.slugify(k)}/"] }.sort_by { |_, n, _| -n }
        extra = chips.empty? ? +'' : section("#{brand} 메뉴 종류별", WooaHub.chips(chips))
        list_page(url[1..-2], brand, list, [['브랜드', '/brand/'], [brand, nil]], extra)
        kinds.each do |k, l|
          list_page("#{url[1..-2]}/#{WooaHub.slugify(k)}", "#{brand} #{k}", l, [['브랜드', '/brand/'], [brand, url], [k, nil]],
                    section("#{brand}의 다른 메뉴", WooaHub.chips(chips.reject { |n, _, _| n == k })))
        end
      end
      @brands = brands
    end

    def index_pages(cats, kind_links)
      body = +crumb([['음식 종류', nil]])
      body << head('음식 종류별 칼로리', "#{cats.size}개 분류", '음식 종류를 고르면 제품·메뉴별 칼로리와 영양성분을 비교할 수 있습니다.')
      body << WooaHub::AD
      kind_links.sort_by { |_, c| -c.size }.each { |cat, chips| body << section(cat, WooaHub.chips(chips)) unless chips.empty? }
      add('kind', '음식 종류별 칼로리 비교', '피자·커피·국·반찬 등 음식 종류별 칼로리와 영양성분.', body)

      body = +crumb([['영양 순위', nil]])
      body << head('영양성분 순위', "#{cats.size}개 분류", '칼로리, 단백질, 당류, 나트륨 기준으로 분류별 순위를 볼 수 있습니다.')
      body << WooaHub::AD
      cats.keys.each do |cat|
        tabs = (@rank_tabs || {})[cat]
        body << section(cat, WooaHub.chips(tabs)) if tabs && !tabs.empty?
      end
      add('rank', '음식 영양성분 순위', '저칼로리·고단백·저당·저염 음식 순위.', body)

      body = +crumb([['브랜드', nil]])
      body << head('브랜드별 메뉴 칼로리', "#{@brands.size}개 브랜드", '프랜차이즈를 고르면 메뉴별 칼로리와 영양성분을 볼 수 있습니다.')
      body << WooaHub::AD
      body << WooaHub.chips(@brands.map { |b, l| [b, l.size, @brand_urls[b]] }.sort_by { |_, n, _| -n })
      add('brand', '프랜차이즈 브랜드별 메뉴 칼로리', '피자·커피·치킨 브랜드별 메뉴 칼로리.', body)
    end

    # 상세 페이지와 분류 페이지에서 새 목록으로 연결
    def link_back(site, raw, kind_links)
      by_slug = raw.to_h { |f| [f['slug'], f] }
      site.pages.each do |page|
        case page.data['layout']
        when 'food'
          f = by_slug[page.data['slug']]
          next unless f

          links = []
          kurl = @kind_urls[[f['category'].to_s, f['subCategory'].to_s]]
          links << { 'name' => "#{f['subCategory']} 칼로리 비교", 'url' => kurl } if kurl
          burl = @brand_urls[f['company'].to_s.strip]
          links << { 'name' => "#{f['company']} 메뉴 칼로리", 'url' => burl } if burl
          page.data['listLinks'] = links
        when 'category'
          chips = kind_links[page.data['cat_name']]
          page.data['kindList'] = chips.map { |n, c, u| { 'name' => n, 'count' => c, 'url' => u } } if chips
        end
      end
    end
  end
end
